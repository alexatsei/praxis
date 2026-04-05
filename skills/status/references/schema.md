# Praxis Data Schema — v1.0.0

## Directory Structure

```
{PRAXIS_ROOT}/
├── .praxis/                          # State directory
│   ├── config.json                   # Runtime config + preferences
│   ├── projects/
│   │   ├── {project-id}.json         # One file per project (isolation)
│   │   └── {project-id}.bak.json     # Auto-backup before every write
│   ├── executions/
│   │   └── {project-id}/
│   │       └── {unix-ts}.json        # Immutable append-only execution logs
│   ├── velocity.json                 # Cross-project estimation history
│   └── templates/                    # Reusable project blueprints
│       └── {template-id}.json
├── outputs/                          # Deliverables (user-facing)
│   └── {project-id}/
│       └── ...files...
└── dashboard.html                    # Status dashboard (auto-generated)
```

---

## Path Resolution

Praxis auto-detects its runtime and never uses hardcoded paths.

```bash
resolve_praxis_root() {
  # 1. Explicit override
  if [ -n "$PRAXIS_ROOT" ]; then
    echo "$PRAXIS_ROOT"
    return
  fi

  # 2. Cowork (scheduled task context)
  if [ -d "/sessions" ]; then
    MNT=$(find /sessions/ -maxdepth 2 -name mnt -type d 2>/dev/null | head -1)
    if [ -n "$MNT" ]; then
      echo "$MNT/claude-cowork/praxis"
      return
    fi
  fi

  # 3. Claude Code / git repo
  if command -v git &>/dev/null; then
    GIT_ROOT=$(git rev-parse --show-toplevel 2>/dev/null)
    if [ -n "$GIT_ROOT" ] && [ -d "$GIT_ROOT/.praxis" ]; then
      echo "$GIT_ROOT"
      return
    fi
  fi

  # 4. Current working directory (if .praxis exists here)
  if [ -d "./.praxis" ]; then
    echo "$(pwd)"
    return
  fi

  # 5. Home fallback
  echo "$HOME/.praxis-data"
}
```

Skills MUST call this function (or equivalent logic) instead of assuming any path.
The resolved root is referred to as `$PRAXIS_ROOT` throughout all skills.

---

## config.json

```json
{
  "version": "1.0.0",
  "created_at": "ISO-8601",
  "runtime": "cowork | claude-code | claude-ai | unknown",
  "defaults": {
    "task_type": "autonomous",
    "retry_max": 2,
    "schedule_cron": "0 9 * * *",
    "velocity_window": 30
  },
  "palette": [
    "#1251C0", "#E8533C", "#10B981", "#F5A623",
    "#7C3AED", "#0891B2", "#D97706", "#BE185D",
    "#6366F1", "#059669", "#DC2626", "#7C2D12"
  ]
}
```

---

## Project File: `{project-id}.json`

```json
{
  "id": "kebab-case-slug",
  "version": "1.0.0",
  "name": "Display Name",
  "goal": "Concrete, verifiable outcome statement.",
  "domain": "writing | research | code | content | analysis | outreach | ops | other",
  "status": "active | paused | done | blocked | archived",
  "priority": "critical | high | medium | low",
  "color": "#hex",

  "created_at": "ISO-8601",
  "updated_at": "ISO-8601",
  "started_at": "ISO-8601 | null",
  "completed_at": "ISO-8601 | null",
  "deadline": "ISO-8601 | null",

  "milestones": [
    {
      "id": "ms-research",
      "title": "Research & Strategy",
      "order": 1,
      "status": "active | done | pending",
      "tasks": ["task-a", "task-b", "task-c"]
    }
  ],

  "tasks": {
    "task-a": {
      "id": "task-a",
      "title": "Short imperative description of work",
      "milestone_id": "ms-research",
      "type": "autonomous | manual | hybrid",
      "status": "pending | ready | running | done | blocked | failed | skipped",
      "depends_on": [],
      "blocked_by": null,

      "estimated_minutes": 60,
      "actual_minutes": null,

      "resources": {
        "mcps_required": [],
        "mcps_discovered": [],
        "skills_required": [],
        "skills_recommended": [],
        "skills_discovered": [],
        "input_files": [],
        "output_files": ["outputs/{pid}/filename.md"]
      },

      "deliverable": "What this task produces — a file, a draft, a dataset",
      "acceptance_criteria": "How to verify this task succeeded",
      "criteria_verifiable": true,
      "criteria_verification_method": "word_count | header_count | file_exists | human_review",
      "needs_human_review": false,
      "notes": "",

      "quality_loop": {
        "evaluator": "skill_evaluation | config_validation | document_validation | execution_test | content_review | general_validation",
        "criteria_type": "string describing evaluation approach",
        "criteria": ["observable, binary, independent criteria strings"],
        "max_iterations": 3,
        "adversarial": false,
        "adversary_confidence_threshold": 0.7,
        "test_corpus": [],
        "test_cases": [],
        "personas": []
      },

      "retry_policy": {
        "max_attempts": 2,
        "strategy": "immediate | linear | exponential"
      },
      "attempt_count": 0,

      "created_at": "ISO-8601",
      "started_at": "ISO-8601 | null",
      "completed_at": "ISO-8601 | null",

      "execution_ids": []
    }
  },

  "schedule": {
    "enabled": true,
    "cron": "0 9 * * *",
    "schedule_name": "praxis-{project-id}-daily",
    "last_scheduled_run": "ISO-8601 | null",
    "next_run": "ISO-8601 | null"
  },

  "metadata": {
    "template_id": null,
    "tags": [],
    "notes": "",
    "context": "Any background context Claude needs to execute well"
  }
}
```

---

## Task Status State Machine

```
                 ┌──────────────────────────────┐
                 │                               │
                 ▼                               │
pending ──► ready ──► running ──► done           │
              │         │                        │
              │         ├──► failed ──► ready (retry)
              │         │       │
              │         │       └──► failed (max retries)
              │         │
              │         └──► blocked ──► ready (unblocked)
              │
              └──► skipped (manual override)
```

**Transitions:**
- `pending → ready`: all tasks in `depends_on` have status `done`
- `ready → running`: execution engine picks it up
- `running → done`: deliverable exists AND acceptance_criteria met
- `running → failed`: execution error or criteria not met
- `failed → ready`: retry_policy allows, attempt_count < max_attempts
- `running → blocked`: missing resource or dependency discovered at runtime
- `blocked → ready`: blocker resolved
- `* → skipped`: user manually skips via /update

**Computing `ready` status:**
```python
def is_ready(task, tasks):
    if task["status"] != "pending":
        return False
    for dep_id in task["depends_on"]:
        if tasks[dep_id]["status"] not in ("done", "skipped"):
            return False
    return True
```

A task with empty `depends_on` is immediately `ready` when the project starts.

---

## Execution Log: `{unix-ts}.json`

Execution logs are **immutable** — never edited after creation.

```json
{
  "id": "exec-{unix-ts}",
  "project_id": "project-slug",
  "task_id": "task-a",
  "triggered_by": "schedule | manual | recovery",
  "started_at": "ISO-8601",
  "completed_at": "ISO-8601",
  "duration_minutes": 45,
  "status": "success | failure | partial",

  "summary": "One paragraph: what was done, key decisions, output produced.",
  "output_files": ["outputs/project-slug/keyword-research.md"],
  "goal_progress": "Honest 1-sentence proximity to goal.",
  "adjustments": "Changes made to remaining tasks, or 'none'.",

  "diagnostics": {
    "error": null,
    "retry_count": 0,
    "resources_used": ["web-search"],
    "resources_missing": []
  }
}
```

---

## velocity.json

```json
{
  "version": "1.0.0",
  "updated_at": "ISO-8601",
  "entries": [
    {
      "project_id": "blog-launch",
      "task_id": "task-a",
      "domain": "research",
      "estimated_minutes": 60,
      "actual_minutes": 140,
      "ratio": 2.33,
      "completed_at": "ISO-8601"
    }
  ],
  "multipliers": {
    "writing": { "median": 0.79, "p75": 1.1, "samples": 14 },
    "research": { "median": 2.33, "p75": 3.1, "samples": 6 },
    "code": { "median": 1.15, "p75": 1.8, "samples": 9 }
  },
  "quality": {
    "first_pass_rate": 0.0,
    "drift_rate": 0.0,
    "re_execution_rate": 0.0,
    "human_review_rate": 0.0,
    "history": []
  }
}
```

**Multiplier calculation:**
- Only uses entries from the last `velocity_window` days (default 30)
- Median is the primary multiplier (robust to outliers)
- p75 is used for deadline risk warnings
- Minimum 3 samples before a multiplier is applied

---

## Template File: `{template-id}.json`

Templates are project skeletons without dates or state.

```json
{
  "id": "content-series",
  "name": "Content Series",
  "description": "Produce N articles with research, writing, and review phases.",
  "domain": "content",
  "parameters": {
    "article_count": { "type": "integer", "default": 5, "prompt": "How many articles?" },
    "topic": { "type": "string", "prompt": "What's the overarching topic?" }
  },
  "milestones": [
    {
      "id_pattern": "ms-research",
      "title": "Research & Strategy",
      "tasks": [
        {
          "id_pattern": "keyword-research",
          "title": "Keyword research for {article_count} articles on {topic}",
          "type": "autonomous",
          "estimated_minutes": 90,
          "depends_on": [],
          "deliverable": "keyword-research.md",
          "acceptance_criteria": "Each article has primary keyword + 3-5 secondary keywords"
        }
      ]
    }
  ]
}
```

Templates use `{parameter}` interpolation. The init skill resolves them.

---

## Project Progress Calculation

```python
def calculate_progress(project):
    tasks = project["tasks"]
    if not tasks:
        return 0
    done = sum(1 for t in tasks.values() if t["status"] in ("done", "skipped"))
    return round(100 * done / len(tasks))
```

Milestone progress uses only tasks within that milestone.

---

## Status Badge Mapping

| Status   | Text color | Background |
|----------|-----------|------------|
| active   | #1251C0   | #EEF4FF    |
| paused   | #64748B   | #F1F5F9    |
| done     | #10B981   | #ECFDF5    |
| blocked  | #7C3AED   | #F5F3FF    |
| archived | #94A3B8   | #F8FAFC    |

| Priority | Text color | Background |
|----------|-----------|------------|
| critical | #B91C1C   | #FEF2F2    |
| high     | #D97706   | #FFFBEB    |
| medium   | #64748B   | #F1F5F9    |
| low      | #94A3B8   | #F8FAFC    |

| Task type  | Text color | Background |
|------------|-----------|------------|
| autonomous | #a05c00   | #fff8ee    |
| manual     | #1554c0   | #eef4ff    |
| hybrid     | #7c3aed   | #f5f3ff    |

---

## Write Safety Protocol

**Every write operation MUST follow this sequence:**

```bash
# 1. Read current file
CURRENT=$(cat "$PRAXIS_ROOT/.praxis/projects/$PID.json")

# 2. Create backup
cp "$PRAXIS_ROOT/.praxis/projects/$PID.json" \
   "$PRAXIS_ROOT/.praxis/projects/$PID.bak.json"

# 3. Write to temp file first
echo "$NEW_DATA" > "$PRAXIS_ROOT/.praxis/projects/$PID.tmp.json"

# 4. Validate JSON
python3 -c "import json; json.load(open('$PRAXIS_ROOT/.praxis/projects/$PID.tmp.json'))" 2>/dev/null
if [ $? -ne 0 ]; then
  echo "ERROR: Invalid JSON — write aborted, backup preserved."
  rm -f "$PRAXIS_ROOT/.praxis/projects/$PID.tmp.json"
  exit 1
fi

# 5. Atomic move
mv "$PRAXIS_ROOT/.praxis/projects/$PID.tmp.json" \
   "$PRAXIS_ROOT/.praxis/projects/$PID.json"
```

**Never write directly to a project file.** Always temp → validate → atomic move.

---

## Rollback

```bash
# Restore from backup
cp "$PRAXIS_ROOT/.praxis/projects/$PID.bak.json" \
   "$PRAXIS_ROOT/.praxis/projects/$PID.json"
```

The `.bak` file always contains the state before the most recent write.
Execution logs in `executions/` are never deleted — they're the source of truth.

---

## Cross-Project Dependencies (future)

Reserved field in project file:
```json
{
  "cross_deps": {
    "task-x": {
      "depends_on_project": "other-project-id",
      "depends_on_task": "task-y"
    }
  }
}
```

Not implemented in v1 — but the schema supports it.
