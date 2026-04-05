---
name: praxis-update
description: >
  Use this skill when the user says "/praxis:update", "update the project", "mark task
  done", "skip this task", "pause the project", "resume the project", "change the goal",
  "add a task", "remove a task", "block this task", "unblock", "change priority",
  "archive the project", "sync praxis", or any request to manually modify Praxis project
  state. Also trigger on "I finished {task}", "done with {task}", "I published the article",
  or any signal that a manual/hybrid task has been completed by the user. This skill handles
  all manual overrides, state synchronization, and project lifecycle changes that aren't
  part of the autonomous execution loop.
metadata:
  version: "1.0.0"
  author: "Praxis"
---

# /praxis:update

Manually modify Praxis project state — mark tasks done, skip tasks, pause/resume
projects, adjust goals, add/remove tasks, and synchronize external state.

Read `references/schema.md` for the data model, state machine, and write safety protocol.

---

## Step 0 — Resolve Environment and Load Project

Use the path resolution function from `references/schema.md` to find `$PRAXIS_ROOT`.

If the user specified a project, load it. Otherwise, use the same auto-select
logic as the execute skill (highest-priority active project).

If no projects exist: "No Praxis projects found. Use `/praxis:init` to create one."

---

## Step 1 — Determine the Update Type

Parse the user's request into one of these update categories:

### Task-Level Updates

| User says | Action | State change |
|-----------|--------|-------------|
| "I finished {task}" / "mark {task} done" | Complete a manual/hybrid task | status → done |
| "Skip {task}" / "don't need {task}" | Skip a task | status → skipped |
| "{task} is blocked by {reason}" | Block a task | status → blocked |
| "Unblock {task}" / "{blocker} is resolved" | Unblock a task | status → ready |
| "Retry {task}" | Reset a failed task | status → ready, reset attempt_count |
| "{task} actually took {N} minutes" | Update actual time | actual_minutes = N |

### Project-Level Updates

| User says | Action | State change |
|-----------|--------|-------------|
| "Pause the project" | Pause execution | project.status → paused |
| "Resume the project" | Resume execution | project.status → active |
| "Archive the project" | Archive (soft delete) | project.status → archived |
| "Change priority to {X}" | Update priority | project.priority → X |
| "Move deadline to {date}" | Update deadline | project.deadline → date |
| "Change the goal to {X}" | Update goal | project.goal → X (with confirmation) |

### Structural Updates

| User says | Action | Notes |
|-----------|--------|-------|
| "Add a task: {description}" | Add task to project | See Step 3 |
| "Remove {task}" | Remove task from project | See Step 4 |
| "Change {task}'s dependencies" | Modify DAG edges | See Step 5 |
| "{task} should depend on {other}" | Add dependency | See Step 5 |
| "Move {task} to {milestone}" | Reassign milestone | Update milestone_id + tasks[] |

### Sync Updates

| User says | Action | Notes |
|-----------|--------|-------|
| "Sync" / "detect progress" | File-based progress detection | See Step 6 |
| "Sync schedule" | Verify/update scheduled task | See Step 7 |
| "Reset learning data" | Clear learning.json | Confirm first |

---

## Step 2 — Execute Task-Level Updates

### Marking a task done

```python
def mark_done(project, task_id, actual_minutes=None):
    task = project["tasks"][task_id]

    # Validate: task must be in a completable state
    assert task["status"] in ("ready", "running", "blocked"), \
        f"Cannot mark {task_id} done — current status is {task['status']}"

    task["status"] = "done"
    task["completed_at"] = now_iso()
    if actual_minutes:
        task["actual_minutes"] = actual_minutes

    # Recompute ready queue — completing this may unlock others
    newly_ready = []
    for tid, t in project["tasks"].items():
        if t["status"] == "pending":
            all_deps_met = all(
                project["tasks"][dep]["status"] in ("done", "skipped")
                for dep in t["depends_on"]
            )
            if all_deps_met:
                t["status"] = "ready"
                newly_ready.append(tid)

    # Update milestone status
    update_milestone_status(project, task["milestone_id"])

    return newly_ready
```

After marking done, report what was unlocked:
```
✅ Marked {task_id} as done.
{If newly_ready}: Unlocked: {list of newly ready tasks}
{If milestone completed}: 🎯 Milestone "{milestone.title}" complete!
```

### Skipping a task

```python
def skip_task(project, task_id, reason="user override"):
    task = project["tasks"][task_id]
    task["status"] = "skipped"
    task["notes"] += f"\nSkipped: {reason} ({now_iso()})"

    # Skipped counts as "satisfied" for dependency purposes
    # Recompute ready queue
    newly_ready = recompute_ready(project)
    return newly_ready
```

**Warning:** If a skipped task is depended on by other tasks, those tasks
will become ready — but their input files may be missing. Flag this:
```
⚠️ {task_id} was skipped but {downstream_tasks} depend on it.
   These tasks may fail due to missing input. Continue? [y/n]
```

### Blocking a task

```python
def block_task(project, task_id, blocked_by):
    task = project["tasks"][task_id]
    task["status"] = "blocked"
    task["blocked_by"] = blocked_by
```

### Unblocking a task

```python
def unblock_task(project, task_id):
    task = project["tasks"][task_id]
    assert task["status"] == "blocked"
    task["status"] = "ready"
    task["blocked_by"] = None
```

### Retrying a failed task

```python
def retry_task(project, task_id):
    task = project["tasks"][task_id]
    assert task["status"] == "failed"
    task["status"] = "ready"
    task["attempt_count"] = 0  # Reset attempts
    task["notes"] += f"\nManual retry requested ({now_iso()})"
```

---

## Step 3 — Adding a Task

When the user wants to add a task to an existing project:

1. **Gather task details** (ask if not provided):
   - Title (required)
   - Milestone (which milestone does it belong to?)
   - Dependencies (what tasks must complete first?)
   - Type (autonomous/manual/hybrid)
   - Estimated minutes
   - Deliverable and acceptance criteria
   - Output files

2. **Generate task ID:**
   ```python
   tid = title.lower()
   tid = re.sub(r'[^a-z0-9\s-]', '', tid)
   tid = re.sub(r'\s+', '-', tid.strip())[:30]
   # Prefix with "task-" if not already
   if not tid.startswith("task-"):
       tid = f"task-{tid}"
   ```

3. **Validate dependencies:**
   - All depends_on IDs must exist in the project
   - Adding this task must not create a circular dependency
   - Run cycle detection before writing

4. **Set initial status:**
   ```python
   if not task["depends_on"]:
       task["status"] = "ready"
   elif all(project["tasks"][d]["status"] in ("done", "skipped") for d in task["depends_on"]):
       task["status"] = "ready"
   else:
       task["status"] = "pending"
   ```

5. **Add to milestone's task list**

6. **Write state using safety protocol**

---

## Step 4 — Removing a Task

When removing a task, handle downstream dependencies:

```python
def remove_task(project, task_id):
    task = project["tasks"][task_id]

    # Check: is anything depending on this task?
    dependents = [
        tid for tid, t in project["tasks"].items()
        if task_id in t["depends_on"]
    ]

    if dependents:
        # Cannot silently remove — ask user what to do
        print(f"⚠️ {task_id} is depended on by: {dependents}")
        print("Options:")
        print("  1. Remove the dependency (dependents become independent)")
        print("  2. Remove the dependents too")
        print("  3. Cancel")
        # Wait for user choice
    else:
        # Safe to remove
        del project["tasks"][task_id]
        # Remove from milestone tasks list
        for ms in project["milestones"]:
            if task_id in ms["tasks"]:
                ms["tasks"].remove(task_id)
```

---

## Step 5 — Modifying Dependencies

When changing the dependency graph:

```python
def add_dependency(project, task_id, depends_on_id):
    """Add a dependency edge: task_id now depends on depends_on_id."""
    task = project["tasks"][task_id]

    # Validate: both tasks exist
    assert depends_on_id in project["tasks"]

    # Validate: no circular dependency
    if creates_cycle(project, task_id, depends_on_id):
        raise ValueError(f"Adding {depends_on_id} → {task_id} creates a cycle")

    task["depends_on"].append(depends_on_id)

    # Recompute status: if the new dep isn't done, task may need to go back to pending
    dep = project["tasks"][depends_on_id]
    if dep["status"] not in ("done", "skipped") and task["status"] == "ready":
        task["status"] = "pending"

def remove_dependency(project, task_id, depends_on_id):
    """Remove a dependency edge."""
    task = project["tasks"][task_id]
    task["depends_on"].remove(depends_on_id)

    # Recompute: may become ready now
    all_deps_met = all(
        project["tasks"][d]["status"] in ("done", "skipped")
        for d in task["depends_on"]
    )
    if all_deps_met and task["status"] == "pending":
        task["status"] = "ready"
```

Always run cycle detection after any dependency change.

---

## Step 6 — File-Based Progress Detection (Sync)

Detect progress by scanning the output directory for deliverables:

```python
def detect_progress(project):
    """Check if output files exist for tasks not yet marked done."""
    updates = []

    for tid, task in project["tasks"].items():
        if task["status"] in ("done", "skipped"):
            continue

        for output_file in task["resources"]["output_files"]:
            full_path = os.path.join(PRAXIS_ROOT, output_file)
            if os.path.exists(full_path) and os.path.getsize(full_path) > 0:
                updates.append({
                    "task_id": tid,
                    "file": output_file,
                    "size": os.path.getsize(full_path),
                    "modified": os.path.getmtime(full_path)
                })

    return updates
```

When files are found:
```
FILE-BASED PROGRESS DETECTED:
  📄 {output_file} exists ({size} bytes, modified {date})
     → Task: {task_id}: {title}
     → Current status: {status}

Mark these tasks as done? [y/all/n/select]
```

Do NOT auto-mark as done without confirmation — the file might be partial
or from a previous failed attempt. Let the user decide.

---

## Step 7 — Schedule Sync

If the project has scheduling enabled, verify the scheduled task exists
and matches the current configuration:

```python
def sync_schedule(project):
    schedule = project["schedule"]
    if not schedule["enabled"]:
        return "Scheduling disabled for this project."

    # Check if scheduled task exists
    # Use list_scheduled_tasks to find praxis-{pid}-daily
    # If missing: offer to recreate
    # If exists but cron differs: offer to update
    # If project is paused/done: offer to disable
```

---

## Step 8 — Goal Change (with safeguards)

Changing the goal is a significant operation — it may invalidate existing tasks.

```
⚠️ GOAL CHANGE REQUEST

Current goal: {project.goal}
New goal: {user's new goal}

This may affect:
  - {n} tasks whose acceptance criteria reference the original goal
  - {n} tasks already completed under the old goal
  - The verification milestone

Options:
  1. Update goal only (keep existing tasks as-is)
  2. Update goal and regenerate acceptance criteria
  3. Update goal and regenerate the entire plan
  4. Cancel

Which option?
```

After a goal change, always note it in the project metadata:
```python
project["metadata"]["notes"] += (
    f"\nGoal changed on {now_iso()}: "
    f"'{old_goal}' → '{project['goal']}'"
)
```

---

## Step 9 — Write State

After ANY update, write state using the safety protocol from schema.md:

```
1. Backup current → .bak.json
2. Write to .tmp.json
3. Validate JSON
4. Atomic move .tmp.json → .json
```

---

## Step 10 — Report

After every update, print a concise summary:

```
UPDATE APPLIED: {description}

Project: {name} ({progress}% complete)
{What changed: task status, new tasks, removed deps, etc.}
{What was unlocked, if anything}
{Next ready tasks, if queue changed}
```

---

## Edge Cases

- **Marking a running task as done:** Allow it — the user may have manually
  completed what the engine was working on.
- **Adding a task to a done milestone:** Reopen the milestone (status → active).
- **Removing the only entry-point task:** Warn — the project will have no
  starting point. Require user to add dependencies to at least one other task.
- **Goal change on a done project:** Ask if they want to reopen it.
- **Updating a task that's currently being executed by a schedule:** The
  schedule will read the updated state on its next run. No conflict.
- **Bulk updates:** If the user provides multiple updates at once, apply
  them all, then recompute the ready queue once at the end.

---

## Notes

- Always recompute the ready queue after any state change. Completing or
  skipping a task can cascade through the DAG.
- Never silently modify the goal or acceptance criteria — these require
  explicit user confirmation.
- The update skill is the ONLY way to manually override task states. The
  execute skill should never mark a task as done without going through
  the quality verification pipeline.
- Write state after every update, not in batch. Use the safety protocol.
