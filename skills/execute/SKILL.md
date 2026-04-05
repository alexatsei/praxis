---
name: praxis-execute
description: >
  Use this skill when the user says "/praxis:execute", "/praxis:run", "run the project",
  "execute the next tasks", "work on the project", "continue the project", "pick up where
  you left off", or any signal that Praxis should advance an active project by executing
  tasks from its ready queue. Also trigger when Praxis is invoked by a scheduled task —
  the scheduled task description will contain instructions to run the execute skill.
  This is the runtime engine of Praxis — it reads the project DAG, identifies ready
  tasks, executes them autonomously with quality controls, handles failures, updates
  state, and advances the project toward its goal. It wires together all 6 reference
  documents (schema, resilience, quality, quality-loops, autonomy, learning) into a
  single execution loop. This skill should also trigger on "run praxis", "praxis go", "execute tasks",
  "work the queue", or when a user references a specific Praxis project and implies
  they want work done on it.
metadata:
  version: "1.0.0"
  author: "Praxis"
---

# /praxis:execute

Run the Praxis execution engine. Load a project, compute the ready queue from the
dependency DAG, and execute tasks autonomously — with full quality controls, failure
recovery, and learning feedback.

**You MUST read these references before proceeding:**
- `references/schema.md` — data model, state machine, write safety protocol
- `references/resilience.md` — failure handling playbook
- `references/quality.md` — quality control protocols (especially Protocols 1–7)
- `references/quality-loops.md` — iterative quality improvement loops (autoresearch-derived)
- `references/autonomy.md` — capability discovery, skill routing, autonomy rules
- `references/learning.md` — method tracking, anti-pattern prevention

---

## Step 0 — Resolve Environment and Load State

### 0a. Resolve PRAXIS_ROOT

Use the path resolution function from `references/schema.md`. Log which runtime
was detected. If `.praxis/` doesn't exist, tell the user to run `/praxis:init` first.

### 0b. Select project

If the user specified a project (by name or ID), load it. Otherwise:

```python
# Auto-select logic:
# 1. If only one active project → select it
# 2. If multiple active projects → pick highest priority, then earliest deadline
# 3. If no active projects → report "No active projects. Use /praxis:init."
```

Load the project file from `$PRAXIS_ROOT/.praxis/projects/{project-id}.json`.
Validate it's well-formed JSON. If corrupted, attempt rollback from `.bak.json`.

### 0c. Load supporting state

```
Load (create with defaults if missing):
  - config.json        → runtime config, retry defaults, velocity window
  - velocity.json      → estimation multipliers, quality history
  - learning.json      → methods, anti-patterns, planning lessons
  - resilience.json    → failure patterns and recovery statistics
```

### 0d. Pre-flight environment health check

Before executing any tasks, verify the environment can support execution:

```bash
# Disk space check (AP-013 prevention)
AVAILABLE_KB=$(df -k "$PRAXIS_ROOT" | tail -1 | awk '{print $4}')
if [ "$AVAILABLE_KB" -lt 102400 ]; then  # < 100MB
  echo "WARNING: Low disk space (${AVAILABLE_KB}KB). Execution may fail."
  # Log alert but don't block — some tasks are small
fi

# Verify write access
touch "$PRAXIS_ROOT/.praxis/.write-test" && rm "$PRAXIS_ROOT/.praxis/.write-test"
```

Check MCP connectivity for any MCPs required by tasks in the ready queue.
If critical MCPs are unreachable, log which tasks are affected before proceeding.

---

## Step 1 — Compute the Ready Queue

The ready queue is the set of tasks whose dependencies are all satisfied.

```python
def compute_ready_queue(project):
    """Return tasks that are ready to execute, ordered by priority."""
    tasks = project["tasks"]
    ready = []

    for tid, task in tasks.items():
        # Promote pending → ready if all deps satisfied
        if task["status"] == "pending":
            all_deps_met = all(
                tasks[dep]["status"] in ("done", "skipped")
                for dep in task["depends_on"]
            )
            if all_deps_met:
                task["status"] = "ready"
                ready.append(task)
        elif task["status"] == "ready":
            ready.append(task)
        elif task["status"] == "failed":
            # Check if eligible for retry
            if task["attempt_count"] < task["retry_policy"]["max_attempts"]:
                task["status"] = "ready"
                ready.append(task)

    # Sort: autonomous before manual, higher priority first
    type_order = {"autonomous": 0, "hybrid": 1, "manual": 2}
    priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}

    ready.sort(key=lambda t: (
        type_order.get(t["type"], 9),
        priority_order.get(project.get("priority", "medium"), 2),
    ))

    return ready
```

### Queue report

Before executing, print the queue:

```
READY QUEUE ({n} tasks):
  1. {task-id}: {title}  [{type}, ~{est}min]
  2. {task-id}: {title}  [{type}, ~{est}min]
  ...

BLOCKED ({n}):
  - {task-id}: waiting on {dep-list}

DONE ({n}/{total}): {progress}%
```

If the queue is empty and the project isn't done, diagnose why:
- All remaining tasks are blocked → report which dependencies are unmet
- All remaining tasks are manual → prompt user for manual task completion
- There's a dependency cycle → this shouldn't happen (validated at init) but check

If the queue is empty and all tasks are done → jump to Step 6 (Project Completion).

---

## Step 2 — Execute Each Ready Task

For each task in the ready queue, run the full execution pipeline.
**Execute only autonomous tasks automatically.** For manual/hybrid tasks,
present the deliverable and prompt the user.

### 2a. Pre-Execution Phase

**Mark task as running:**
```python
task["status"] = "running"
task["started_at"] = now_iso()
task["attempt_count"] += 1
# Write state immediately (with safety protocol)
```

**Capability inventory** (from autonomy.md):
```
CAPABILITY INVENTORY for task {task_id}:
  Built-in tools: [list available]
  Connected MCPs: [list relevant mcp__* tools]
  Available skills: [list matching skills from available_skills]
  Task-declared resources:
    Required skills: {task.resources.skills_required}
    Recommended skills: {task.resources.skills_recommended}
    Required MCPs: {task.resources.mcps_required}
```

**Pre-flight checks** (from autonomy.md):
1. Required skills available? Check against available_skills list.
2. Required MCPs connected? Check for `mcp__*` tool presence.
3. Input files exist? Verify `task.resources.input_files` on disk.
   If an input file is the output of a dependency, verify the dep is done
   AND the file exists AND is non-empty (resilience.md §4b).

**Load required skills:**
For each skill in `task.resources.skills_required`:
- Read the skill's SKILL.md
- Note any additional references it points to
- These instructions SUPPLEMENT Praxis quality controls, not replace them

**Write pre-execution anchor** — follow quality.md Protocol 1 exactly.
Copy task description and goal VERBATIM from the project file into the anchor.

**Anti-pattern prevention** (learning.md):
Check `learning.json` anti_patterns for any matching this task's domain or
type. For each matching anti-pattern:
- Read its `prevention` field
- Add prevention steps to execution plan
- For high-severity anti-patterns, verify prevention before proceeding

### 2b. Execution Phase

**Execute the task** following autonomy.md §The Autonomy Protocol (Rules 1–5)
and §Execution Engine Integration. During execution, apply quality.md
Protocols 2 (evidence), 4 (drift), and 7 (root-cause debugging) as needed.

If a skill not declared at plan time would help, discover and load it per
autonomy.md §Dynamic Discovery. Log to `task.resources.skills_discovered`.

**For autonomous tasks:**
Execute fully. Produce the deliverable file(s) at the expected output path.

**For hybrid tasks:**
Produce the deliverable, then present it to the user with clear instructions
on what action they need to take (publish, send, approve, etc.).

**For manual tasks:**
Present the user with:
- What needs to be done
- Specific step-by-step instructions
- What to report back when done
- Mark as `blocked_by: "user_action"` until confirmed complete

**Handling failures during execution:**
Consult `references/resilience.md` for the matching failure category:

| Failure type | Resilience reference |
|-------------|---------------------|
| MCP/tool failure | §1 (Tool & MCP Failures) |
| Data loss or corruption | §2 (Data Integrity) |
| Stale data or wrong target | §3 (Context & State Errors) |
| File/output issues | §4 (Output Quality Failures) |
| External service issues | §5 (External Dependency Failures) |
| Auth/permissions | §6 (Permission & Access Failures) |
| Timeout/performance | §7 (Performance Failures) |
| Rate limiting | §8 (Rate Limiting & Throttling) |
| User error/misconfig | §9 (User Error & Misconfiguration) |
| Platform problems | §10 (Platform-Specific Issues) |
| Credential cascade | §11 (Infrastructure/Deployment) |
| Disk/resource exhaustion | §12 (Platform Resource Mgmt) |

Apply the recovery strategy from the matching section. If recovery fails
after exhausting the resilience playbook, mark the task appropriately
(blocked or failed).

### 2c. Post-Execution Verification Phase

Run quality.md's full verification pipeline in this order:

1. **Evidence-based verification** — Protocol 2. Prove the work was done, don't self-assess.
2. **Goal-drift check** — Protocol 4. Re-read goal + task + anchor from FILES, not memory. If drift detected → do NOT mark done.
3. **Acceptance criteria check** — Protocol 3. Run programmatic verification where `criteria_verifiable` is true; flag `needs_human_review` otherwise.
4. **Quality loop** — If `task.quality_loop` exists, run the iterative quality
   loop per `quality-loops.md`. Evaluate against task-specific criteria, diagnose
   failures, iterate with surgical fixes, respect max iteration limits. If the
   loop reaches max iterations with failures remaining, mark `needs_human_review`.
5. **Adversarial self-check** — Protocol 6, Layer 2. Run only for `priority: critical|high` or tasks involving external writes.

### 2d. Decision and State Update

Based on verification results:

```
ALL CHECKS PASS:
  → task.status = "done"
  → task.completed_at = now_iso()
  → task.actual_minutes = elapsed since started_at
  → Write execution log (see Step 3)
  → Update velocity (see Step 4)
  → Log method to learning.json (see Step 5)

CRITERIA PARTIALLY MET:
  → task.status = "done"
  → task.needs_human_review = true
  → Log what specifically needs review

DRIFT DETECTED:
  → DO NOT mark done
  → Log drift description
  → If re-executable: reset and retry with corrected approach
  → If not: task.status = "blocked", document what went wrong

EXECUTION FAILED:
  → If attempt_count < max_attempts:
      task.status = "ready" (retry on next pass)
      Log failure details for learning
  → If attempt_count >= max_attempts:
      task.status = "failed"
      Log comprehensive failure diagnostic

BLOCKED:
  → task.status = "blocked"
  → task.blocked_by = "specific blocker description"
  → Document completed_portion if partial work was done
  → Document user_action_needed if applicable
```

**Write state using safety protocol** (schema.md):
```
1. Backup current → .bak.json
2. Write to .tmp.json
3. Validate JSON
4. Atomic move .tmp.json → .json
```

**CRITICAL: Write state after EVERY task completion, not in batch.**
If execution is interrupted, completed work is preserved.

---

## Step 3 — Write Execution Log

Write an immutable execution log per schema.md §Execution Log.

Path: `$PRAXIS_ROOT/.praxis/executions/{project-id}/{unix-ts}.json`

In addition to the base schema fields, include these execute-specific diagnostics:

```python
"diagnostics": {
    # ... base fields from schema.md ...
    "skills_declared": task["resources"]["skills_required"],
    "skills_discovered": task["resources"].get("skills_discovered", []),
    "anti_patterns_prevented": [],  # AP-IDs actively avoided
    "quality_checks": {
        "anchor_written": True,
        "evidence_verified": True,
        "drift_check_passed": True,
        "criteria_met_first_pass": True,
        "adversarial_check_run": False,
        "adversarial_found_issue": False
    }
},
"method": {
    "id": "method-identifier",
    "approach": "Description of the method/approach used",
    "domain": task_domain,
    "would_use_again": True
}
```

Execution logs are **append-only** — never edit after creation.

---

## Step 4 — Update Velocity Data

After each task completion, update `velocity.json` per schema.md §velocity.json:

1. Append a new entry with project_id, task_id, domain, estimated/actual minutes, ratio
2. Recalculate domain multipliers using only entries within the velocity_window
3. Append to quality history: drift_detected, criteria_met_first_pass, required_human_review, required_re_execution, adversarial_found_issue
4. Recalculate quality rates (first_pass_rate, drift_rate, re_execution_rate, human_review_rate)

Write velocity.json using the safety protocol.

---

## Step 5 — Update Learning Data

After each task, update `learning.json` per learning.md:

1. **Log method effectiveness** (Level 2): Update or create method entry with outcome (first_pass_success, required_revision, drift_detected, failed). Recalculate first_pass_rate.
2. **Log anti-pattern encounters**: If an anti-pattern was detected (not just prevented), increment its frequency and append an example.
3. **Update skill effectiveness**: Track times_used, times_helped for each skill that was invoked.
4. **Pattern extraction** (Level 3): Every 10 completed tasks, run the cross-project pattern extraction process from learning.md §Level 3 — promote effective methods, flag ineffective ones, generate planning_lessons.

Write learning.json using the safety protocol.

---

## Step 6 — Recompute and Continue

After each task completes, recompute the ready queue:

```python
# Completing a task may unlock new tasks
new_ready = compute_ready_queue(project)

if new_ready:
    # Continue execution — loop back to Step 2
    continue_execution(new_ready)
elif all_tasks_done(project):
    # All tasks complete — run project completion
    run_project_completion(project)
elif only_manual_tasks_remain(new_ready):
    # All remaining ready tasks are manual
    present_manual_tasks(new_ready)
else:
    # No ready tasks but project not done
    report_blocked_state(project)
```

**Important:** Do NOT batch all tasks then write state. Write state after
EACH task. This ensures that if execution is interrupted (timeout, crash,
context limit), completed work is preserved.

---

## Step 7 — Project Completion

When all tasks are done (or done + skipped):

### 7a. Run the verification milestone

Every Praxis project has a final verification milestone. Execute it:

```
FINAL VERIFICATION:
  1. Re-read the project GOAL from the project file
  2. List every output file produced across all tasks
  3. Verify each output exists and is non-empty
  4. Check: does the collection of outputs satisfy the goal?
  5. Run a holistic drift check: is there coherence across outputs?
     (e.g., if 5 articles were produced, are they internally consistent?)
```

### 7b. Generate project completion report

```
✅ Project Complete: {project.name}

Goal: {project.goal}
Status: {"ACHIEVED" | "PARTIALLY ACHIEVED" | "NEEDS REVIEW"}

Milestones:
  ✅ {Milestone 1}: {n}/{n} tasks done
  ✅ {Milestone 2}: {n}/{n} tasks done
  ...

Outputs:
  - {file path}: {brief description}
  - {file path}: {brief description}

Execution stats:
  Total time: {sum of actual_minutes}min (estimated: {sum of estimated}min)
  Tasks: {done}/{total} ({skipped} skipped, {failed} failed)
  First-pass rate: {quality metric}%
  Velocity ratio: {actual/estimated}

Learning:
  Methods logged: {count}
  Anti-patterns prevented: {list}
  Anti-patterns encountered: {list}
  Skills discovered: {list}

{If any tasks failed or were skipped:}
Incomplete items:
  - {task}: {reason}
```

### 7c. Update project status

```python
project["status"] = "done"
project["completed_at"] = now_iso()
# Write using safety protocol
```

### 7d. Archive or keep

If all tasks are done and verified:
- The project remains in `.praxis/projects/` for history
- Execution logs remain in `.praxis/executions/{pid}/`
- Output files remain in `outputs/{pid}/`

---

## Step 8 — Scheduling Integration

### When triggered by schedule

If this execution was triggered by a scheduled task (not manual invocation):

1. The scheduled task will contain the project ID in its description
2. Load the project and execute normally (Steps 0-7)
3. After execution, if work remains:
   - Confirm the schedule is still active
   - The next scheduled run will pick up remaining tasks
4. If all work is done:
   - Mark the project as complete
   - Optionally disable the scheduled task (or let it run — it'll
     see an empty queue and exit cleanly)

### When running manually

If the user invoked this skill directly:

1. Execute all ready autonomous tasks in one pass
2. For manual/hybrid tasks: present them and wait for user input
3. After each manual task is confirmed, recompute the queue and continue
4. Continue until the queue is empty or all remaining tasks need user action

---

## Execution Session Summary

At the end of each execution session (whether all tasks are done or not),
print a summary:

```
EXECUTION SESSION SUMMARY
─────────────────────────
Project: {name} ({progress}% complete)

Completed this session:
  ✅ {task-id}: {title}  [{actual_min}min]
  ✅ {task-id}: {title}  [{actual_min}min]

Still in progress:
  🔄 {task-id}: {title}  [blocked: {reason}]

Ready for next session:
  ◆ {task-id}: {title}  [~{est}min]

{If scheduled:}
Next scheduled run: {next_run}

{If manual tasks pending:}
Waiting on you:
  ◇ {task-id}: {title}
    → {what the user needs to do}
```

---

## Edge Cases

- **Empty ready queue at start:** All tasks are blocked or done. Diagnose
  and report (don't just exit silently).

- **Task depends on a failed task:** The dependent stays `pending`. Report
  the chain: "task-B blocked because task-A failed."

- **Task output file already exists:** Check if it's from a previous attempt.
  If the task was already done, skip. If it's a stale partial, delete and
  re-execute.

- **Task requires MCP that's not connected:** Mark task as blocked with
  specific diagnosis: "Requires {mcp_name}. Connect via: {instructions}."

- **Execution timeout / context limit:** This is why we write state after
  every task. On the next invocation, the engine picks up where it left off.

- **Circular dependency discovered at runtime:** Should never happen (validated
  at init), but if it does: log error, mark affected tasks as blocked, continue
  with unaffected tasks.

- **Scheduled run finds project paused/archived:** Exit cleanly, log that the
  project is paused. Don't execute paused projects.

- **Multiple projects with ready tasks:** Execute one project per invocation
  unless the user requests otherwise. Use the priority-based auto-select from
  Step 0b.

- **Human review pending on a task:** Do not mark dependent tasks as ready
  until the human review is resolved. Present what needs review.

---

## Anti-Pattern Guards

These guards are checked during every execution run:

| Guard | Anti-Pattern | Check |
|-------|-------------|-------|
| Verify IDs before use | AP-001 (Phantom ID) | List/search, confirm resolution |
| Match entity to spec | AP-004 (Wrong Target) | Read-back after every write |
| Don't produce guides as deliverables | AP-002 (Meta-Output) | Drift check: is output an action or a doc about an action? |
| Don't reduce scope silently | AP-003 (Scope Collapse) | Compare word count / section count to spec |
| Verify target before acting | AP-005 (Stale Context) | Fresh lookup, don't trust cached values |
| Don't claim completion without evidence | AP-006 (False Completion) | Evidence-based verification on every task |
| Check credential scope | AP-007 (Credential Cascade) | Verify service account scope before MCP calls |
| Monitor context size | AP-008 (Context Bloat) | If conversation is long, offload to files |
| Use canonical source | AP-009 (Source of Truth) | Read from project file, not memory |
| Verify tool availability | AP-010 (Manifest-Handler) | Ping tools before relying on them |
| Root-cause before fixing | AP-011 (Debugging Loop) | Protocol 7 mandatory for all fixes |
| Check file freshness | AP-012 (Stale File) | Verify file timestamps before using as input |
| Monitor disk space | AP-013 (Resource Exhaustion) | Pre-flight check in Step 0d |
| Avoid I/O conflicts | AP-014 (I/O Channel) | Don't mix stdout logging with MCP communication |
| Validate tool response | AP-015 (Silent Degradation) | Check that tool responses are meaningful, not empty |

---

## Notes

- **The goal is sacred; the plan adapts.** If a task's approach isn't working,
  change the approach — not the goal. If the goal itself is wrong, that requires
  user input.

- **Write state obsessively.** After every task, after every significant state
  change. The write safety protocol exists so you can write often without risk.

- **Execution logs are the source of truth.** If there's ever a question about
  what happened, the execution logs have the answer. They're immutable and
  comprehensive.

- **Learning is automatic.** You don't need to consciously "learn" — just log
  your methods and outcomes honestly. The pattern extraction process (Step 5d)
  does the rest.

- **Partial completion is valuable.** A project that's 70% done is infinitely
  more useful than one that's 0% done because the engine gave up at the first
  blocker.

- **Respect the quality protocols even when they feel slow.** The anchor
  statement, drift check, and evidence verification exist because Claude's
  self-evaluation has known blindspots. Skipping them is how wrong work gets
  marked as done.
