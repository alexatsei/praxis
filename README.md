# Praxis

**Autonomous project execution engine for Claude.**

Praxis turns goals into dependency-aware execution plans and runs them — automatically, reliably, across sessions. Hand Claude a goal, get back completed deliverables.

## Why Praxis?

Most project tools think in **days** or **lists**. Praxis thinks in **goals → milestones → tasks → actions**, connected by a dependency graph. Tasks that can run in parallel do. Tasks that depend on each other wait. The system learns from every execution to make future plans better.

| Capability | Traditional tools | Praxis |
|-----------|------------------|--------|
| Task ordering | Linear / calendar-based | Dependency DAG — parallel when possible |
| Failure handling | Manual intervention | Auto-retry, fallback strategies, self-healing |
| Estimation | Static guesses | Velocity-tracked, improves over time |
| Data safety | Single file or database | Per-project files, atomic writes, auto-backup |
| Portability | Platform-specific | Auto-detects Cowork / Claude Code / standalone |
| Quality control | Self-assessment | Evidence-based verification, goal-drift detection |
| Learning | None | Tracks method effectiveness, anti-patterns, planning lessons |
| Verification | Optional | Mandatory — every project ends with a goal check |

## Skills

| Skill | Trigger | Status |
|-------|---------|--------|
| `/praxis:init` | Create a new project from a goal or template | ✅ v1.0 |
| `/praxis:execute` | Run the ready queue — full autonomous execution loop | ✅ v1.0 |
| `/praxis:status` | Dashboard + diagnostics — HTML or text | ✅ v1.0 |
| `/praxis:plan` | View/edit the task DAG, critical path analysis | ✅ v1.0 |
| `/praxis:update` | Manual overrides, sync, lifecycle management | ✅ v1.0 |

## Installation

### Claude Code
```bash
# From plugin marketplace
/plugin marketplace add alexatsei/praxis

# Or manual
cp -r skills/* ~/.claude/skills/
```

### Cowork
Install via the Claude plugin directory, or drop the repo in your Cowork workspace.

### Standalone
```bash
git clone https://github.com/alexatsei/praxis.git
cd praxis
# Skills are in skills/ — point your agent at them
```

## Architecture

```
praxis/
├── .claude-plugin/        # Cowork plugin manifest
├── skills/
│   ├── references/        # Shared reference docs (all skills read these)
│   │   ├── schema.md      # Data model + state machine + write safety
│   │   ├── resilience.md  # Failure handling playbook (12 categories)
│   │   ├── quality.md     # Quality control protocols (7 protocols)
│   │   ├── autonomy.md    # Capability discovery + skill routing
│   │   └── learning.md    # Recursive learning system + 15 anti-patterns
│   ├── init/
│   │   └── SKILL.md       # Create a project from a goal
│   ├── execute/
│   │   └── SKILL.md       # Run the ready queue autonomously
│   ├── status/
│   │   └── SKILL.md       # Dashboard + diagnostics
│   ├── plan/
│   │   └── SKILL.md       # View/edit the task DAG
│   └── update/
│       └── SKILL.md       # Manual overrides + sync
├── scripts/
│   └── validate.py        # JSON schema validator
├── templates/
│   └── content-series.json # Example template
└── README.md
```

### Data model

Projects are stored as individual JSON files (not one monolithic blob):
- `.praxis/projects/{id}.json` — one per project, with auto-backup
- `.praxis/executions/{id}/{timestamp}.json` — immutable execution logs
- `.praxis/velocity.json` — cross-project estimation data
- `.praxis/templates/` — reusable project blueprints

### Task state machine

```
pending → ready → running → done
                    ├→ failed → ready (retry)
                    └→ blocked → ready (unblocked)
```

Tasks become `ready` when all their dependencies are `done`. No calendar required.

### Write safety

Every write: backup current → write to temp → validate JSON → atomic move.
A bad write can never corrupt state. Rollback is always one `cp` away.

## License

MIT
