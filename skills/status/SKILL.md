---
name: praxis-status
description: >
  Use this skill when the user says "/praxis:status", "/praxis:dashboard", "project status",
  "how's the project", "show progress", "praxis overview", "what's the status", "show me
  the dashboard", or any request to see the current state of one or more Praxis projects.
  Also trigger on "how far along", "what's done", "what's next", "what's blocked",
  "project health", or when the user asks about task progress, velocity, quality metrics,
  or execution history for a Praxis project. Generates either a rich HTML dashboard or a
  clean text summary depending on the environment.
metadata:
  version: "1.0.0"
  author: "Praxis"
---

# /praxis:status

Display the current state of Praxis projects — progress, task DAG, velocity,
quality metrics, blockers, and execution history.

Read `references/schema.md` for the data model and status badge colors.

---

## Step 0 — Resolve Environment and Load State

Use the path resolution function from `references/schema.md` to find `$PRAXIS_ROOT`.

Load all projects from `$PRAXIS_ROOT/.praxis/projects/*.json`.
Load `velocity.json` and `learning.json` if they exist.

If no projects exist, report: "No Praxis projects found. Use `/praxis:init` to create one."

If the user specified a project, show that project only. Otherwise show all active
projects (status != "archived").

---

## Step 1 — Compute Project Metrics

For each project, compute:

```python
def compute_metrics(project):
    tasks = project["tasks"]
    total = len(tasks)
    done = sum(1 for t in tasks.values() if t["status"] in ("done", "skipped"))
    running = sum(1 for t in tasks.values() if t["status"] == "running")
    ready = sum(1 for t in tasks.values() if t["status"] == "ready")
    blocked = sum(1 for t in tasks.values() if t["status"] == "blocked")
    failed = sum(1 for t in tasks.values() if t["status"] == "failed")
    pending = sum(1 for t in tasks.values() if t["status"] == "pending")

    progress = round(100 * done / total) if total > 0 else 0

    estimated_total = sum(t["estimated_minutes"] for t in tasks.values())
    actual_spent = sum(
        t["actual_minutes"] for t in tasks.values()
        if t["actual_minutes"] is not None
    )
    estimated_remaining = sum(
        t["estimated_minutes"] for t in tasks.values()
        if t["status"] not in ("done", "skipped")
    )

    # Milestone progress
    milestones = []
    for ms in project["milestones"]:
        ms_tasks = [tasks[tid] for tid in ms["tasks"]]
        ms_done = sum(1 for t in ms_tasks if t["status"] in ("done", "skipped"))
        ms_total = len(ms_tasks)
        milestones.append({
            "id": ms["id"],
            "title": ms["title"],
            "progress": round(100 * ms_done / ms_total) if ms_total > 0 else 0,
            "done": ms_done,
            "total": ms_total,
            "status": "done" if ms_done == ms_total else "active" if ms_done > 0 else "pending"
        })

    return {
        "total": total, "done": done, "running": running, "ready": ready,
        "blocked": blocked, "failed": failed, "pending": pending,
        "progress": progress,
        "estimated_total": estimated_total,
        "actual_spent": actual_spent,
        "estimated_remaining": estimated_remaining,
        "milestones": milestones
    }
```

---

## Step 2 — Choose Output Format

### Option A: HTML Dashboard (preferred in Cowork)

Generate a self-contained HTML file with embedded CSS and JS. Save to
`$PRAXIS_ROOT/dashboard.html`.

The dashboard should include:

**Header:**
- Project name, goal (truncated), status badge, priority badge
- Overall progress bar with percentage
- Key stats: tasks done/total, time spent/estimated, velocity ratio

**Milestone Timeline:**
- Horizontal or vertical timeline showing milestones in order
- Each milestone shows: name, progress bar, task count
- Color-code: done (green), active (blue), pending (gray)

**Task DAG Visualization:**
- Show tasks organized by milestone
- Draw dependency arrows between tasks
- Color-code by status: done (green), ready (blue), running (amber),
  blocked (purple), failed (red), pending (gray), skipped (light gray)
- Show task type indicator: ◆ sequential, ◇ parallel
- On hover/click: show task details (est/actual time, acceptance criteria,
  output files)

**Ready Queue:**
- List of tasks that are ready to execute
- Show type (auto/manual/hybrid) and estimated time
- Highlight if any are overdue (based on velocity estimates)

**Blockers Panel:**
- List of blocked or failed tasks
- Show blocker reason and what's needed to unblock
- Show downstream impact (which tasks are waiting on each blocker)

**Velocity Chart:**
- If velocity data exists: bar chart of estimated vs. actual per domain
- Show multiplier values

**Quality Metrics:**
- First-pass rate, drift rate, re-execution rate
- Trend arrow if enough history (improving/declining)

**Execution History:**
- Recent execution log entries (last 10)
- Show task, duration, status, method used

**Learning Insights:**
- Anti-patterns encountered in this project
- Most effective methods for this domain
- Skills that were discovered at runtime

#### HTML Template Structure

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Praxis — {project.name}</title>
  <style>
    /* Use schema.md badge colors for status/priority */
    /* Clean, modern design — no external dependencies */
    /* Responsive layout */
  </style>
</head>
<body>
  <header><!-- project name, goal, badges, progress --></header>
  <main>
    <section id="milestones"><!-- milestone timeline --></section>
    <section id="dag"><!-- task DAG visualization --></section>
    <section id="ready-queue"><!-- ready tasks --></section>
    <section id="blockers"><!-- blocked/failed tasks --></section>
    <section id="velocity"><!-- velocity chart --></section>
    <section id="quality"><!-- quality metrics --></section>
    <section id="history"><!-- execution history --></section>
    <section id="learning"><!-- learning insights --></section>
  </main>
  <script>
    // Data embedded as JSON
    const projectData = {/* full project JSON */};
    const velocityData = {/* velocity.json */};
    const learningData = {/* learning.json */};
    // Render dashboard dynamically
  </script>
</body>
</html>
```

Use the status badge colors from `schema.md`:
- Status badges: active=#1251C0, paused=#64748B, done=#10B981, blocked=#7C3AED
- Priority badges: critical=#B91C1C, high=#D97706, medium=#64748B, low=#94A3B8
- Task type: autonomous=#a05c00, manual=#1554c0, hybrid=#7c3aed

For the DAG visualization, use either:
- SVG with computed layout (preferred for clean rendering)
- CSS grid with connection lines (simpler, still effective)

After generating, present the dashboard file:
```
[View your Praxis dashboard](computer:///{PRAXIS_ROOT}/dashboard.html)
```

### Option B: Text Summary (fallback for non-Cowork environments)

If HTML rendering isn't appropriate, print a clean text summary:

```
╔══════════════════════════════════════════════════════╗
║  PRAXIS: {project.name}                             ║
╚══════════════════════════════════════════════════════╝

Goal: {goal}
Status: {status}  Priority: {priority}  Deadline: {deadline or "none"}

Progress: [{████████░░░░░░░░░░}] {progress}%
  Done: {done}  Ready: {ready}  Running: {running}
  Blocked: {blocked}  Failed: {failed}  Pending: {pending}

Time: {actual_spent}min spent / {estimated_total}min estimated
      ~{estimated_remaining}min remaining

─── MILESTONES ───────────────────────────────────────
  {✅|🔵|⬜} {Milestone 1}: [{████░░}] {done}/{total}
  {✅|🔵|⬜} {Milestone 2}: [{██░░░░}] {done}/{total}
  ...

─── READY QUEUE ──────────────────────────────────────
  ◆ {task-id}: {title}           [{type}, ~{est}min]
  ◆ {task-id}: {title}           [{type}, ~{est}min]

─── BLOCKERS ─────────────────────────────────────────
  🔴 {task-id}: {title}
     Reason: {blocked_by}
     Impact: blocks {downstream tasks}

─── RECENT ACTIVITY ──────────────────────────────────
  ✅ {task-id}: {title} [{actual_min}min, {date}]
  ❌ {task-id}: {title} [failed, {date}]

─── QUALITY ──────────────────────────────────────────
  First-pass rate: {rate}%
  Drift rate: {rate}%
  Velocity ratio: {actual/estimated}
```

---

## Step 3 — Multi-Project Overview

If showing all projects, generate a summary view first:

```
PRAXIS PROJECTS
───────────────────────────────────────────────────────
  {color} {name}        [{status}] [{priority}]
         {progress}% │ {ready} ready │ {blocked} blocked
         ~{remaining}min remaining

  {color} {name}        [{status}] [{priority}]
         {progress}% │ {ready} ready │ {blocked} blocked
         ~{remaining}min remaining
```

For the HTML dashboard, show a project selector/tabs if multiple projects.

---

## Edge Cases

- **No execution history:** Show "No executions yet. Run `/praxis:execute`
  to start."
- **No velocity data:** Skip velocity chart, show "Not enough data yet."
- **Project is done:** Show completion report instead of active dashboard.
- **Project is paused:** Show dashboard with a prominent "PAUSED" banner.
- **All tasks blocked:** Highlight the root blocker (the one everything
  depends on) and suggest next steps.
- **Learning data empty:** Skip learning section, show "System learning
  begins after first project execution."

---

## Notes

- The dashboard is regenerated on every `/praxis:status` invocation — it's
  always current, never stale.
- Keep the HTML dashboard under 500 lines if possible. Embedded data should
  be the project JSON, not a separate file.
- The text summary should always work, even if the HTML fails. It's the
  fallback for every environment.
- Use the project's assigned color from the palette for visual identity.
