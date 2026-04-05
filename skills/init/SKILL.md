---
name: praxis-init
description: >
  Use this skill when the user says "/praxis:init", "/praxis:new", "start a project",
  "track a new project", "I want to build X", "plan a project", "create a project",
  "new praxis project", or describes a goal they want Claude to autonomously execute
  over multiple sessions. Also trigger when the user says "init from template",
  "use the content template", or references a Praxis template by name. This is the
  entry point for Praxis — the autonomous project execution engine. It captures the
  goal, prompts for quality criteria, generates a DAG-based execution plan with
  milestones, dependency-aware tasks, and quality loop gates, sets up scheduling,
  and initializes all state files with write-safety guarantees. Use this skill even when the user casually describes wanting to
  "get something done over the next few days" or "have Claude work on X in the
  background" — these are project creation signals.
metadata:
  version: "1.0.0"
  author: "Praxis"
---

# /praxis:init

Create a new Praxis project. Praxis doesn't just track work — it executes it
autonomously, task by task, with dependency awareness, self-healing on failure,
and velocity-based estimation that improves over time.

Read `references/schema.md` for the full data model, path resolution, and write
safety protocol. Read `references/resilience.md` for the failure-handling playbook.
Read `references/quality.md` for quality control protocols — particularly the
acceptance criteria standards (Protocol 3) which govern how you write criteria
during plan generation. Read `references/quality-loops.md` for the iterative quality
improvement system — particularly §Criteria Generation by Task Type and §Quality Gate
Tasks in the DAG, which govern how you generate quality loop configurations and gate
tasks during plan creation. Read `references/autonomy.md` for the capability discovery
and skill-routing model. Read `references/learning.md` for the recursive learning
system that improves planning and execution over time.
**You must read schema.md and quality-loops.md before proceeding.**

---

## Step 0 — Resolve environment

Determine `$PRAXIS_ROOT` using the path resolution function in `references/schema.md`.
Log which runtime was detected (cowork / claude-code / claude-ai / fallback).

If `.praxis/` doesn't exist at the resolved root, initialize it:

```bash
PRAXIS_ROOT=$(resolve_praxis_root)
mkdir -p "$PRAXIS_ROOT/.praxis/projects"
mkdir -p "$PRAXIS_ROOT/.praxis/executions"
mkdir -p "$PRAXIS_ROOT/.praxis/templates"
mkdir -p "$PRAXIS_ROOT/.praxis/alerts"
mkdir -p "$PRAXIS_ROOT/outputs"
```

If `config.json` doesn't exist, create it with defaults from the schema.

If `resilience.json` doesn't exist, initialize it:
```json
{
  "version": "1.0.0",
  "updated_at": "<now>",
  "patterns": [],
  "statistics": {
    "total_failures": 0,
    "total_recoveries": 0,
    "recovery_rate": 0.0,
    "most_common_category": null,
    "mean_time_to_recover_minutes": null
  }
}
```

If `learning.json` doesn't exist, initialize it with the seed anti-patterns
from `references/learning.md` (AP-001 through AP-006) and empty containers
for methods, effective_patterns, planning_lessons, and skill_effectiveness.

---

## Step 1 — Capture goal and parameters

Gather the essentials. Use structured questions (AskUserQuestion if available,
otherwise ask in one round):

| Field | What to ask | Notes |
|-------|-------------|-------|
| `goal` | "What's the concrete outcome?" | Must be verifiable — "X exists and meets Y criteria" |
| `domain` | Infer from goal, confirm if ambiguous | writing, research, code, content, analysis, outreach, ops, other |
| `priority` | critical / high / medium / low | Default: medium. Ask only if context doesn't make it obvious |
| `deadline` | "Any deadline?" | Optional. ISO-8601 date or null |
| `context` | "Any background I need?" | URLs, files, prior work, constraints. Store in metadata.context |
| `template` | Check if a template fits | If templates exist in `.praxis/templates/`, offer matching ones |
| `quality_criteria` | "If you were reviewing the outputs yourself, what specific things would you check? What would make you send something back for revision?" | Store in metadata. Used to generate per-task quality loop criteria. If user can't articulate: generate reasonable defaults per task type and note them for review. See quality-loops.md §The quality criteria prompt. |

**DO NOT ask for tasks or milestones.** You generate those in Step 2.

If the user provides a vague goal like "work on my blog", push back:
> "I need a concrete outcome I can verify. Something like 'Publish 5 SEO-optimized
> articles on {topic} to {platform}' — what specifically should exist when this is done?"

---

## Step 2 — Generate the execution plan

Build a milestone + task DAG. This is the core differentiator from linear planners.

### Milestone design rules

1. Group tasks into 2-5 milestones representing phases of work
2. Milestones are sequential by default, but tasks WITHIN a milestone can be parallel
3. Every project ends with a **verification milestone** — Claude checks if the goal is met
4. Name milestones as noun phrases: "Research & Strategy", "Content Production", "Review & Launch"

### Task design rules

1. Every task must have a concrete verb: "Write", "Research", "Build", "Analyze", "Draft"
2. Every task must declare its `output_files` — what file(s) it produces
3. Every task must have `acceptance_criteria` — how to verify it succeeded.
   **Criteria must be binary and measurable whenever possible** (see quality.md
   Protocol 3). Ask: "could a script verify this?" If yes, it's a good criterion.
   If no, either make it more specific or tag it `"needs_human_review": true`.
   
   Good: "Article ≥1500 words, ≥5 H2 sections, keyword appears ≥3 times"
   Bad: "Article is well-written and engaging"
4. Tasks with no dependencies (`depends_on: []`) are immediately `ready` when the project starts
5. Tasks that can run independently of each other should NOT depend on each other
6. Estimate minutes honestly using velocity data if available
7. Declare skill dependencies where known (see autonomy.md):
   - `skills_required`: skills the task MUST follow (e.g. docx skill for Word docs)
   - `skills_recommended`: skills that would improve quality but aren't mandatory
   - If `velocity.json` contains `skill_routing_history`, check if this task's
     domain/type has historically benefited from specific skills and add them
     to `skills_recommended` automatically

### Dependency rules

- A task can depend on 0 or more other tasks (by task ID)
- Dependencies must be within the same project (cross-project deps are v2)
- Circular dependencies are forbidden — validate before writing
- If task B uses the output of task A, B depends on A
- If tasks C and D both only need task A's output, C and D are parallel (no dep on each other)

### Type classification

| Type | Who executes | When |
|------|-------------|------|
| `autonomous` | Claude, via schedule or /execute | No user involvement needed |
| `manual` | User, prompted by Claude | Requires clicking, posting, approving, or real-world action |
| `hybrid` | Claude creates deliverable, user takes action with it | Claude drafts, user publishes/sends |

**Decision heuristic:** If Claude can produce the final artifact without any human
clicking, posting, or approving → `autonomous`. If the output needs to go somewhere
Claude can't reach (live publish, email send, payment) → `manual` or `hybrid`.

### Quality loop configuration

For each task, determine if it needs a quality loop (see quality-loops.md §Quality
Gate Tasks in the DAG). If yes:

1. Identify the task type (skill, config, document, code, content)
2. Generate criteria appropriate to the type (see quality-loops.md §Criteria by Type)
3. Incorporate the user's `quality_criteria` from Step 1 if provided
4. Set evaluator type: single-judge (default) or adversarial (for critical/high priority)
5. Set max_iterations from task type defaults
6. Add the `quality_loop` field to the task
7. Optionally create an explicit quality gate task that depends on the parent task

**Criteria must pass the three-part test:** Observable (can you point to evidence?),
Binary (unambiguous yes/no?), Independent (evaluable without reference to other criteria?).
Use the autoresearch hierarchy: concrete diagnostic facts > worked examples > form
constraints. Avoid abstract guidance or evaluative concepts — these require human judgment.

### Velocity adjustment

If `velocity.json` exists and has ≥3 samples for this domain:
```python
adjusted_estimate = raw_estimate * multipliers[domain]["median"]
```
Note the adjustment in the task's `notes` field.

### Learning-informed planning

If `learning.json` exists, apply accumulated intelligence to the plan:

1. **Method recommendations:** For each task, check if learning.methods has
   a high first_pass_rate method for this domain/task type. If so, add to
   the task's notes: "Preferred method: {method} ({rate}% first-pass rate
   across {n} executions)."

2. **Anti-pattern prevention:** Check learning.anti_patterns for any matching
   this domain. Add prevention instructions to relevant tasks' notes. For
   high-severity anti-patterns, encode prevention into acceptance_criteria.

3. **Skill recommendations:** Check learning.skill_effectiveness. If a skill
   has helped ≥3 times for this task type, add it to skills_recommended.
   If helped ≥6 times with zero "unnecessary" marks, promote to skills_required.

4. **Planning structure:** Check learning.planning_lessons for medium/high
   confidence lessons about this domain. Apply to milestone ordering and
   task dependencies. (Example: "Content projects with front-loaded research
   complete faster" → ensure research is milestone 1.)

5. **Estimation refinement:** If learning has method-specific timing data,
   note the quality/speed tradeoff: "research-web-first takes 1.2x estimate
   but 90% first-pass rate vs. research-knowledge-first at 0.8x but 60%."

If learning.json is empty or doesn't exist (cold start), skip this step
and proceed with general best practices. The system self-improves starting
from the second project.

### Example plan structure

Goal: "Produce a 5-part technical blog series on DeFi mechanics"

```
Milestone 1: "Research & Planning" (order: 1)
  task-research     → Research DeFi landscape, competitors, gaps    [autonomous, 90min, deps: none]
  task-outline      → Create series outline with 5 article topics   [autonomous, 45min, deps: task-research]

Milestone 2: "Content Production" (order: 2)
  task-article-1    → Write article 1: "What is DeFi"              [autonomous, 120min, deps: task-outline]
  task-article-2    → Write article 2: "AMM Mechanics"             [autonomous, 120min, deps: task-outline]
  task-article-3    → Write article 3: "Lending Protocols"         [autonomous, 120min, deps: task-outline]
  task-article-4    → Write article 4: "Yield Strategies"          [autonomous, 120min, deps: task-outline]
  task-article-5    → Write article 5: "Risk Management"           [autonomous, 120min, deps: task-outline]
  ↑ Articles 1-5 are PARALLEL — they all only depend on the outline

Milestone 3: "Review & Publish" (order: 3)
  task-review       → Internal consistency review + cross-links     [autonomous, 60min, deps: task-article-1..5]
  task-seo          → SEO optimization pass on all 5 articles       [autonomous, 45min, deps: task-review]
  task-publish      → Publish to blog platform                      [manual, 30min, deps: task-seo]

Milestone 4: "Verification" (order: 4)
  task-verify       → Verify goal met: 5 articles published, SEO-optimized [autonomous, 15min, deps: task-publish]
```

Notice: articles 1-5 can execute in parallel because they only depend on the outline,
not on each other. This is the DAG advantage over day-by-day planning.

---

## Step 3 — Validate the plan

Before writing anything, run these checks:

```python
# 1. No circular dependencies
def has_cycle(tasks):
    visited = set()
    path = set()
    def dfs(tid):
        if tid in path: return True  # cycle!
        if tid in visited: return False
        visited.add(tid); path.add(tid)
        for dep in tasks[tid]["depends_on"]:
            if dfs(dep): return True
        path.remove(tid)
        return False
    return any(dfs(t) for t in tasks)

# 2. All depends_on references exist
assert all(d in tasks for t in tasks.values() for d in t["depends_on"])

# 3. At least one task has no dependencies (entry point)
assert any(not t["depends_on"] for t in tasks.values())

# 4. Every task has output_files and acceptance_criteria
assert all(t["resources"]["output_files"] and t["acceptance_criteria"] for t in tasks.values())

# 5. Milestone tasks list matches actual task.milestone_id assignments
for ms in milestones:
    assert all(tasks[tid]["milestone_id"] == ms["id"] for tid in ms["tasks"])
```

If any check fails, fix the plan before proceeding. Never write an invalid plan.

---

## Step 4 — Write project state

Follow the **Write Safety Protocol** from `references/schema.md`:

1. Generate the full project JSON per the schema
2. Set initial task statuses:
   - Tasks with empty `depends_on` → `"ready"`
   - All others → `"pending"`
3. Create the output directory: `mkdir -p "$PRAXIS_ROOT/outputs/{project-id}/"`
4. Write using: temp file → validate JSON → atomic move
5. Create empty execution log directory: `mkdir -p "$PRAXIS_ROOT/.praxis/executions/{project-id}/"`

**Project ID generation:**
```python
pid = goal.lower()
pid = re.sub(r'[^a-z0-9\s-]', '', pid)  # strip special chars
pid = re.sub(r'\s+', '-', pid.strip())    # spaces to hyphens
pid = pid[:40]                             # truncate
# If collision, append -2, -3, etc.
```

**Color assignment:** First unused color from `config.json` palette.

---

## Step 5 — Set up scheduling (Cowork only)

If runtime is Cowork and the project has autonomous tasks:

Use `create_scheduled_task` MCP tool:

```
taskName: "praxis-{project-id}-daily"

description: |
  Praxis autonomous execution engine for project: "{project name}"

  Goal: {goal}

  Instructions:
  1. Resolve PRAXIS_ROOT using the path resolution logic
  2. Read the project file at .praxis/projects/{project-id}.json
  3. Compute the ready queue: tasks where all depends_on are "done" AND status is "ready"
  4. Execute each ready autonomous task in priority order
  5. For each: create deliverable, validate against acceptance_criteria
  6. On success: status → "done", log execution, update velocity
  7. On failure: retry per policy, then status → "failed" with diagnostics
  8. Recompute ready queue (completing tasks may unlock new ones)
  9. Write state using the write safety protocol (backup → temp → validate → move)

  Data: $PRAXIS_ROOT/.praxis/projects/{project-id}.json
  Outputs: $PRAXIS_ROOT/outputs/{project-id}/

cron: "{schedule.cron}"
```

If NOT Cowork, note in the confirmation:
> "Scheduling requires Cowork. Run `/praxis:execute` manually or set up your own cron."

---

## Step 6 — Present confirmation

Show a structured summary. Do NOT use a wall of JSON — use a readable format:

```
✅ Praxis project created: {name}

Goal: {goal}
Domain: {domain}  Priority: {priority}  Deadline: {deadline or "none"}

Plan: {n_milestones} milestones, {n_tasks} tasks ({n_auto} autonomous, {n_manual} manual)

  ┌ {Milestone 1 name}
  │  ◆ {task-a title}                        [auto, ~{est}min]
  │  ◆ {task-b title}                        [auto, ~{est}min]
  │  ◆ {task-c title}  ← depends: a, b      [auto, ~{est}min]
  │
  ┌ {Milestone 2 name}
  │  ◆ {task-d title}  ← depends: c         [auto, ~{est}min]
  │  ◇ {task-e title}  ← depends: c         [auto, ~{est}min]  ┐ parallel
  │  ◇ {task-f title}  ← depends: c         [auto, ~{est}min]  ┘
  ...

Ready now: {list of tasks with status "ready"}
Estimated total: ~{sum of estimates}min ({adjusted note if velocity applied})

{If Cowork}: ⚡ Scheduled: {cron} — autonomous tasks run automatically.
{If not}: Run /praxis:execute to start working.

State: {$PRAXIS_ROOT}/.praxis/projects/{pid}.json
Outputs: {$PRAXIS_ROOT}/outputs/{pid}/
```

Use ◆ for sequential tasks and ◇ for tasks that run in parallel with siblings.

---

## Template-Based Init

If the user says "init from template" or names a known template:

1. List available templates from `$PRAXIS_ROOT/.praxis/templates/`
2. Let the user pick one (or auto-match by name)
3. Prompt for template parameters (defined in the template's `parameters` field)
4. Interpolate `{parameter}` in all task titles, deliverables, acceptance criteria
5. Proceed from Step 3 (validate) onward — the template replaces Step 2

---

## Edge Cases

- **Duplicate project name:** Append `-2`, `-3` etc. to the ID. Warn the user.
- **Zero autonomous tasks:** Skip scheduling. Note "all tasks are manual."
- **Single-task project:** Valid. One milestone, one task, one verification task.
- **User provides tasks explicitly:** Accept them, but still validate dependencies
  and fill in missing fields (acceptance_criteria, estimates, output_files).
- **Goal is too vague:** Push back. Don't accept "do stuff" — require a verifiable outcome.
- **Template not found:** List available templates, or fall back to manual plan generation.

---

## Notes

- The plan is a means, not a constraint. The goal is sacred; the plan adapts.
- Never front-load: spread work across milestones realistically.
- Parallel tasks are a superpower — use them whenever tasks are independent.
- Every task should visibly advance toward the goal. No filler tasks.
- The verification milestone is mandatory. It's how Praxis knows it succeeded.
