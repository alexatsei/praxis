---
name: praxis-plan
description: >
  Use this skill when the user says "/praxis:plan", "show the plan", "view the DAG",
  "show dependencies", "visualize the plan", "edit the plan", "reorder tasks",
  "restructure the project", "show me the task graph", "dependency graph", "what depends
  on what", "critical path", or any request to view or edit the task dependency graph
  for a Praxis project. Also trigger on "replan", "rethink the approach", "the plan
  needs to change", "add a milestone", "reorder milestones", or any structural editing
  request that goes beyond single-task updates (those go to /praxis:update).
  This skill focuses on the DAG — viewing, understanding, and restructuring it.
metadata:
  version: "1.0.0"
  author: "Praxis"
---

# /praxis:plan

View and edit the Praxis task dependency graph. Visualize the DAG, identify the
critical path, restructure milestones, reorder tasks, and replan portions of the
project while preserving completed work.

Read `references/schema.md` for the data model and task state machine.

---

## Step 0 — Resolve Environment and Load Project

Use the path resolution function from `references/schema.md` to find `$PRAXIS_ROOT`.
Load the specified project (or auto-select the highest-priority active project).

---

## Step 1 — Determine the Action

Parse the user's request into one of these modes:

| Mode | Trigger | Description |
|------|---------|-------------|
| **View** | "show plan", "view DAG", "dependencies" | Read-only visualization |
| **Critical Path** | "critical path", "bottleneck", "longest path" | Compute and highlight the critical path |
| **Edit** | "edit plan", "restructure", "reorder" | Interactive plan modification |
| **Replan** | "replan", "rethink", "regenerate plan" | Regenerate portions while keeping done work |
| **Add Milestone** | "add milestone", "new phase" | Insert a new milestone into the project |
| **Reorder Milestones** | "reorder milestones", "swap phases" | Change milestone ordering |

---

## Step 2 — View Mode: DAG Visualization

### Text-based DAG (always available)

Render the task graph showing dependencies and status:

```
PROJECT: {name}
GOAL: {goal}

┌─ MS1: {Milestone 1 title} ──────────────────────
│
│  ◆ task-a: {title}                    [✅ done, 45min]
│  │
│  ├──► ◆ task-b: {title}              [✅ done, 30min]
│  │
│  └──► ◆ task-c: {title}              [✅ done, 60min]
│        │
│        ├──► ◆ task-d: {title}         [🔵 ready, ~40min]
│        │
│        └──► ◇ task-e: {title}         [🔵 ready, ~40min]  ┐
│             ◇ task-f: {title}         [🔵 ready, ~40min]  ┘ parallel
│
├─ MS2: {Milestone 2 title} ──────────────────────
│
│  ◆ task-g: {title}                    [⬜ pending]
│  │  ← depends: task-d, task-e, task-f
│  │
│  └──► ◆ task-h: {title}              [⬜ pending]
│
├─ MS3: Verification ─────────────────────────────
│
│  ◆ task-verify: {title}              [⬜ pending]
│     ← depends: task-h
│

Legend: ◆ sequential  ◇ parallel  ✅ done  🔵 ready  🔶 running
        🟣 blocked  🔴 failed  ⬜ pending  ⏭️ skipped
```

#### Symbol key for status:
- `✅` done — completed and verified
- `🔵` ready — dependencies met, queued for execution
- `🔶` running — currently being executed
- `🟣` blocked — waiting on external action or resource
- `🔴` failed — execution failed (may be retryable)
- `⬜` pending — waiting on dependencies
- `⏭️` skipped — manually skipped

### HTML-based DAG (in Cowork)

Generate an interactive HTML visualization using SVG:

```html
<!-- Task nodes as rounded rectangles, color-coded by status -->
<!-- Dependency arrows as SVG paths -->
<!-- Click/hover on nodes for detail panel -->
<!-- Milestones as labeled groups/containers -->
<!-- Critical path highlighted with bold/colored edges -->
```

Save to `$PRAXIS_ROOT/plan.html` and present:
```
[View your project plan](computer:///{PRAXIS_ROOT}/plan.html)
```

---

## Step 3 — Critical Path Analysis

The critical path is the longest dependency chain — the sequence of tasks
that determines the minimum project duration.

```python
def compute_critical_path(project):
    """Find the longest path through the DAG by estimated time."""
    tasks = project["tasks"]

    # Build adjacency list (reversed: task → dependents)
    dependents = {tid: [] for tid in tasks}
    for tid, task in tasks.items():
        for dep in task["depends_on"]:
            dependents[dep].append(tid)

    # Find entry points (no dependencies)
    entries = [tid for tid, t in tasks.items() if not t["depends_on"]]

    # Longest path from each entry using topological order
    # Distance = sum of estimated_minutes along the path
    dist = {tid: 0 for tid in tasks}
    predecessor = {tid: None for tid in tasks}

    # Topological sort
    from collections import deque
    in_degree = {tid: len(t["depends_on"]) for tid, t in tasks.items()}
    queue = deque(tid for tid, d in in_degree.items() if d == 0)
    topo_order = []

    while queue:
        node = queue.popleft()
        topo_order.append(node)
        for dep in dependents[node]:
            in_degree[dep] -= 1
            if in_degree[dep] == 0:
                queue.append(dep)

    # Compute longest path
    for tid in topo_order:
        task = tasks[tid]
        for dep_id in task["depends_on"]:
            new_dist = dist[dep_id] + tasks[dep_id]["estimated_minutes"]
            if new_dist > dist[tid]:
                dist[tid] = new_dist
                predecessor[tid] = dep_id

    # Find the end node with maximum distance
    end_node = max(dist, key=lambda t: dist[t] + tasks[t]["estimated_minutes"])

    # Trace back the path
    path = []
    node = end_node
    while node is not None:
        path.append(node)
        node = predecessor[node]
    path.reverse()

    total_time = dist[end_node] + tasks[end_node]["estimated_minutes"]

    return path, total_time
```

Present the critical path:

```
CRITICAL PATH ({total_time}min estimated):

  {task-a} [{est}min] ──► {task-c} [{est}min] ──► {task-g} [{est}min] ──► {task-h} [{est}min]

This is the minimum time to complete the project, even with perfect parallelism.

Bottleneck tasks (on critical path, not yet done):
  ◆ {task-c}: {title} [~{est}min, status: {status}]
  ◆ {task-g}: {title} [~{est}min, status: {status}]

Parallel work available while critical path runs:
  ◇ {task-d}: {title} [~{est}min]  — can run alongside {task-g}
```

---

## Step 4 — Edit Mode: Interactive Plan Modification

For structural edits, walk the user through changes with validation:

### Available edit operations:

```
PLAN EDITOR — {project.name}
─────────────────────────────
What would you like to change?

  1. Add a task
  2. Remove a task
  3. Move a task to a different milestone
  4. Change task dependencies
  5. Add a milestone
  6. Remove a milestone
  7. Reorder milestones
  8. Change task estimates
  9. Change acceptance criteria
  10. Bulk edit (describe changes in natural language)
```

For operations 1-4, delegate to the `/praxis:update` skill's task-level
operations (Steps 3-5 in update/SKILL.md).

### Adding a milestone

```python
def add_milestone(project, title, order=None, tasks=None):
    """Add a new milestone to the project."""
    # Generate ID
    ms_id = f"ms-{title.lower().replace(' ', '-')[:20]}"

    # Determine order
    if order is None:
        # Insert before the verification milestone
        verification_ms = next(
            (ms for ms in project["milestones"] if "verif" in ms["title"].lower()),
            None
        )
        if verification_ms:
            order = verification_ms["order"]
            # Shift verification and later milestones up
            for ms in project["milestones"]:
                if ms["order"] >= order:
                    ms["order"] += 1
        else:
            order = len(project["milestones"]) + 1

    milestone = {
        "id": ms_id,
        "title": title,
        "order": order,
        "status": "pending",
        "tasks": tasks or []
    }

    project["milestones"].append(milestone)
    project["milestones"].sort(key=lambda ms: ms["order"])

    return milestone
```

### Removing a milestone

```python
def remove_milestone(project, ms_id):
    """Remove a milestone. Tasks must be reassigned or removed first."""
    milestone = next(ms for ms in project["milestones"] if ms["id"] == ms_id)

    if milestone["tasks"]:
        print(f"⚠️ Milestone '{milestone['title']}' has {len(milestone['tasks'])} tasks.")
        print("Options:")
        print("  1. Move tasks to another milestone")
        print("  2. Remove tasks too")
        print("  3. Cancel")
        # Handle user choice
    else:
        project["milestones"].remove(milestone)
        # Renumber remaining milestones
        for i, ms in enumerate(project["milestones"]):
            ms["order"] = i + 1
```

### Reordering milestones

```python
def reorder_milestones(project, new_order):
    """Reorder milestones. new_order is a list of milestone IDs in desired order."""
    ms_map = {ms["id"]: ms for ms in project["milestones"]}

    for i, ms_id in enumerate(new_order):
        ms_map[ms_id]["order"] = i + 1

    project["milestones"].sort(key=lambda ms: ms["order"])
```

**Important:** Reordering milestones doesn't change task dependencies.
The DAG is the source of truth for execution order. Milestones are a
grouping mechanism, not an ordering constraint. Warn the user if the
new milestone order conflicts with the dependency graph.

---

## Step 5 — Replan Mode

When the user wants to regenerate portions of the plan:

### Preserve completed work

```python
def replan(project, scope="remaining"):
    """Regenerate the plan while preserving completed work."""

    # Identify what's been done
    done_tasks = {
        tid: task for tid, task in project["tasks"].items()
        if task["status"] in ("done", "skipped")
    }
    done_outputs = set()
    for task in done_tasks.values():
        done_outputs.update(task["resources"]["output_files"])

    if scope == "remaining":
        # Remove all non-done tasks
        for tid in list(project["tasks"].keys()):
            if tid not in done_tasks:
                del project["tasks"][tid]

        # Clean up milestone task lists
        for ms in project["milestones"]:
            ms["tasks"] = [t for t in ms["tasks"] if t in done_tasks]

        # Now regenerate remaining work
        # Use the same plan generation logic as init (Step 2)
        # but starting from the current state:
        #   - Available inputs include outputs of done tasks
        #   - Goal hasn't changed
        #   - Learning data informs the new plan
```

### Partial replan

If the user wants to regenerate just one milestone or a subset:

```
REPLAN SCOPE
─────────────
What should I replan?

  1. Everything not yet done
  2. A specific milestone: {list milestones with pending/ready tasks}
  3. Specific tasks: {list}
  4. Just the approach (keep tasks, change methods/estimates)
```

After replanning:
1. Validate the new plan (cycle detection, dependency integrity)
2. Show a diff: what changed
3. Confirm before writing

---

## Step 6 — Validation

After any plan edit, run validation:

```python
def validate_plan(project):
    errors = []

    # 1. No circular dependencies
    if has_cycle(project["tasks"]):
        errors.append("CRITICAL: Circular dependency detected")

    # 2. All dependency references are valid
    for tid, task in project["tasks"].items():
        for dep in task["depends_on"]:
            if dep not in project["tasks"]:
                errors.append(f"Broken reference: {tid} depends on {dep} (doesn't exist)")

    # 3. At least one entry point
    entry_points = [
        tid for tid, t in project["tasks"].items()
        if not t["depends_on"]
    ]
    if not entry_points:
        errors.append("No entry points: every task has dependencies")

    # 4. All tasks belong to a milestone
    all_ms_tasks = set()
    for ms in project["milestones"]:
        all_ms_tasks.update(ms["tasks"])

    orphans = set(project["tasks"].keys()) - all_ms_tasks
    if orphans:
        errors.append(f"Orphaned tasks (no milestone): {orphans}")

    unmatched = all_ms_tasks - set(project["tasks"].keys())
    if unmatched:
        errors.append(f"Milestone references non-existent tasks: {unmatched}")

    # 5. Every task has output_files and acceptance_criteria
    for tid, task in project["tasks"].items():
        if not task["resources"]["output_files"]:
            errors.append(f"{tid}: missing output_files")
        if not task["acceptance_criteria"]:
            errors.append(f"{tid}: missing acceptance_criteria")

    # 6. Verification milestone exists
    has_verify = any("verif" in ms["title"].lower() for ms in project["milestones"])
    if not has_verify:
        errors.append("Missing verification milestone")

    return errors
```

If errors are found, show them and refuse to write until fixed:
```
⚠️ PLAN VALIDATION FAILED:
  - {error 1}
  - {error 2}

Fix these before saving. What would you like to do?
```

---

## Step 7 — Write State

After validated edits, write using the safety protocol from schema.md.

Show a summary of what changed:

```
PLAN UPDATED: {project.name}
─────────────────────────────
Changes:
  + Added: {task-x}: {title}
  - Removed: {task-y}: {title}
  ~ Modified: {task-z}: added dependency on {task-a}
  ↕ Reordered: milestones {old order} → {new order}

Validation: ✅ passed
State written: {project file path}

Current status: {done}/{total} tasks done ({progress}%)
Ready queue: {list of ready tasks}
```

---

## Edge Cases

- **Editing a done project:** Ask if they want to reopen it first.
- **Removing the verification milestone:** Refuse. The verification milestone
  is mandatory. "The verification milestone is required by Praxis. You can
  modify its tasks but not remove the milestone."
- **Adding a dependency that creates a cycle:** Reject with explanation of
  the cycle path.
- **Replan with no done tasks:** Equivalent to starting fresh. Suggest
  using `/praxis:init` with updated goal instead.
- **Conflicting milestone order and dependency order:** Warn but allow.
  Milestones are labels; the DAG is the execution authority.
- **Very large plan (50+ tasks):** Paginate the text view. For HTML, use
  collapsible milestone sections.

---

## Notes

- The DAG is the source of truth for execution order. Milestones are visual
  groupings. You can have a task in Milestone 2 that depends on nothing in
  Milestone 1 — that's valid, just potentially confusing.
- Always run validation before writing. An invalid plan can break the
  execution engine.
- Show diffs before applying structural changes. The user should see
  exactly what will change.
- The replan feature is powerful but risky — it can discard partially
  completed work if misused. Always confirm scope before regenerating.
