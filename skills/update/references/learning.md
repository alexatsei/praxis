# Praxis Learning System Reference — v1.0.0

This document defines how Praxis learns from its own execution history
to improve future planning, execution quality, and failure prevention.
The learning system operates across three levels, from reactive failure
cataloging to proactive pattern generalization.

**Both `/praxis:init` and `/praxis:execute` read this reference.**
- Init uses learning data to generate better plans
- Execute logs the data that drives learning

---

## Architecture Overview

```
                    ┌─────────────────────────────────┐
                    │        learning.json             │
                    │  (single file, append-friendly)  │
                    └──────────┬──────────────────────┘
                               │
              ┌────────────────┼────────────────┐
              │                │                │
    Level 1: Failure    Level 2: Method    Level 3: Pattern
    Cataloging          Effectiveness      Generalization
              │                │                │
         resilience.json   Per-execution    Cross-project
         (existing)        method logs      aggregation
              │                │                │
         "What broke"    "What works"     "What to do
                                           differently"
```

All learning data lives in `$PRAXIS_ROOT/.praxis/learning.json`.
This file is the system's long-term memory — it persists across
projects and sessions.

---

## learning.json Schema

```json
{
  "version": "1.0.0",
  "updated_at": "ISO-8601",

  "methods": {
    "method-id": {
      "id": "method-id",
      "domain": "research | writing | code | content | analysis | outreach | ops",
      "task_pattern": "Short description of the task type this method applies to",
      "approach": "Description of the specific approach/method used",
      "samples": 0,
      "outcomes": {
        "first_pass_success": 0,
        "required_revision": 0,
        "drift_detected": 0,
        "failed": 0
      },
      "first_pass_rate": 0.0,
      "avg_quality_score": 0.0,
      "notes": [],
      "first_seen": "ISO-8601",
      "last_seen": "ISO-8601"
    }
  },

  "anti_patterns": [
    {
      "id": "ap-001",
      "description": "What went wrong",
      "context": "When/where this tends to happen",
      "frequency": 0,
      "severity": "high | medium | low",
      "prevention": "What to do instead",
      "detection": "How to notice this is happening",
      "examples": [
        {
          "project_id": "...",
          "task_id": "...",
          "what_happened": "Specific incident description",
          "date": "ISO-8601"
        }
      ],
      "first_seen": "ISO-8601",
      "last_seen": "ISO-8601"
    }
  ],

  "effective_patterns": [
    {
      "id": "ep-001",
      "description": "What works well",
      "context": "When/where this applies",
      "frequency": 0,
      "impact": "high | medium | low",
      "method": "How to apply this pattern",
      "evidence": "Why we believe this works (data points)",
      "first_seen": "ISO-8601",
      "last_seen": "ISO-8601"
    }
  ],

  "planning_lessons": [
    {
      "id": "pl-001",
      "domain": "content",
      "lesson": "Projects that front-load research milestones have higher completion rates",
      "evidence": {
        "supporting_projects": ["pid-1", "pid-2"],
        "counter_projects": [],
        "confidence": "high | medium | low"
      },
      "recommendation": "For content projects, always make research a prerequisite milestone",
      "first_seen": "ISO-8601",
      "last_seen": "ISO-8601"
    }
  ],

  "skill_effectiveness": {
    "skill-name": {
      "times_used": 0,
      "times_helped": 0,
      "times_unnecessary": 0,
      "best_for": ["task types where this skill consistently helps"],
      "not_useful_for": ["task types where this skill doesn't add value"],
      "notes": []
    }
  },

  "statistics": {
    "total_tasks_executed": 0,
    "total_projects_completed": 0,
    "overall_first_pass_rate": 0.0,
    "overall_drift_rate": 0.0,
    "most_effective_method_by_domain": {},
    "most_common_anti_pattern": null,
    "learning_entries_count": 0
  }
}
```

---

## Level 1: Failure Cataloging (existing, enhanced)

This level already exists in `resilience.json`. The enhancement is to
cross-reference failures with learning.json so that recurring failures
generate anti-patterns automatically.

### When to write a Level 1 entry

After any task execution that encounters a failure:

```python
# In the execution log:
if execution.status in ("failure", "partial"):
    # 1. Log to resilience.json (existing behavior)
    # 2. Check: does this failure match an existing anti-pattern?
    matching = find_anti_pattern(failure_description)
    if matching:
        matching.frequency += 1
        matching.last_seen = now
        matching.examples.append(this_incident)
    else:
        # 3. New failure type — create anti-pattern candidate
        # Don't promote to anti-pattern until frequency >= 2
        # (once is an incident, twice is a pattern)
        add_candidate_anti_pattern(failure_description, context)
```

### Anti-pattern promotion rule

A failure becomes a cataloged anti-pattern when:
- It has occurred **2+ times** across different tasks or projects
- OR it occurred once but with **high severity** (data loss, wrong-target
  execution, irreversible action on wrong entity)

Single-occurrence low-severity failures stay in resilience.json only.

---

## Level 2: Method Effectiveness Tracking

This is the core new capability. For every task execution, the system
logs not just *what was done* but *how it was done* and *how well it worked*.

### What constitutes a "method"

A method is a reusable approach to a type of task. Examples:

| Method ID | Domain | Approach |
|-----------|--------|----------|
| `research-web-first` | research | Start with web search, synthesize from sources, supplement with training knowledge |
| `research-knowledge-first` | research | Draft from training knowledge, verify and augment with web search |
| `writing-outline-then-draft` | writing | Create detailed outline, then write section by section |
| `writing-stream-of-consciousness` | writing | Write complete draft in one pass, then revise |
| `code-test-first` | code | Write tests, then implement to pass them |
| `code-implement-first` | code | Write implementation, then add tests |
| `seo-keyword-driven` | content | Research keywords first, structure content around them |
| `seo-topic-driven` | content | Write naturally about topic, optimize for keywords after |
| `browser-screenshot-before-click` | ops | Screenshot current state before any UI interaction |
| `browser-direct-navigation` | ops | Navigate directly to target without screenshot verification |

### When to log a method observation

After every task completion (success or failure), the execute skill logs:

```json
{
  "task_id": "task-a",
  "project_id": "blog-launch",
  "domain": "research",
  "method_id": "research-web-first",
  "outcome": "first_pass_success | required_revision | drift_detected | failed",
  "quality_score": 0.85,
  "time_vs_estimate": 1.2,
  "skills_used": ["seo-research"],
  "notes": "Web search produced 5 high-quality sources. No revision needed.",
  "timestamp": "ISO-8601"
}
```

**Quality score** is computed from the post-execution checks:
```python
quality_score = 1.0
if required_revision: quality_score -= 0.3
if drift_detected: quality_score -= 0.4
if criteria_partially_met: quality_score -= 0.2
if needs_human_review: quality_score -= 0.1
# Clamp to [0.0, 1.0]
```

### Method identification

The execute skill identifies which method it used by answering:
"What was my primary approach to this task?"

This is logged AFTER execution, not before — you don't always know your
method until you've done the work. The key descriptors:

1. **Starting point:** Where did I begin? (web search, training knowledge,
   existing file, template, tool output)
2. **Primary technique:** What was the main work pattern? (synthesize from
   sources, draft then revise, test then implement, step-by-step UI navigation)
3. **Iteration pattern:** How many passes? (single pass, outline → draft,
   multiple revisions, no iteration)

Combine these into a method ID. If it matches an existing method in
learning.json, use that ID. If it's new, create a new entry.

### Aggregation

After logging, update the method's aggregate statistics:

```python
method = learning.methods[method_id]
method.samples += 1
method.outcomes[outcome] += 1
method.first_pass_rate = method.outcomes.first_pass_success / method.samples
method.avg_quality_score = running_average(method.avg_quality_score, quality_score)
method.last_seen = now
```

---

## Level 3: Pattern Generalization

This level derives cross-project insights that improve future planning.
It runs periodically — not after every task, but after project completion
or every 10 task completions.

### Pattern extraction process

When a project completes (or at the 10-task checkpoint):

```
1. Read all execution logs for this project
2. Read learning.json current state
3. Ask these analytical questions:

   METHOD COMPARISON:
   - For tasks in the same domain, which methods had higher first_pass_rate?
   - Did any method consistently require revision while another didn't?
   - Did any method produce drift while another didn't?

   PLANNING ANALYSIS:
   - Did the milestone ordering work well? Were tasks ready when expected?
   - Were any tasks significantly over/underestimated? (velocity already
     tracks this, but learning.json correlates it with method choice)
   - Did the dependency graph match the actual execution flow, or did
     tasks need reordering?

   SKILL ANALYSIS:
   - Which skills were declared but not used? (skills_recommended that
     were skipped)
   - Which skills were discovered at runtime? (should they have been
     declared?)
   - Did using a skill correlate with higher quality scores?

   FAILURE ANALYSIS:
   - Were there recurring failures across tasks? (anti-pattern candidates)
   - Did any failure have a root cause in the plan itself? (bad estimates,
     wrong dependencies, missing prerequisites)

4. For any finding with supporting evidence from 2+ data points:
   Write to the appropriate section of learning.json:
   - Method effectiveness → methods{}
   - Planning insight → planning_lessons[]
   - Skill effectiveness → skill_effectiveness{}
   - Recurring failure → anti_patterns[]
   - Recurring success → effective_patterns[]
```

### Confidence levels

Patterns are tagged with confidence based on evidence:

| Confidence | Criteria |
|------------|----------|
| low | 2-3 supporting data points, no counter-evidence |
| medium | 4-7 supporting data points, minimal counter-evidence |
| high | 8+ supporting data points OR 4+ with zero counter-evidence |

Only `medium` and `high` confidence patterns influence future planning.
`low` confidence patterns are tracked but not acted on.

---

## How Learning Data Feeds Back into Planning

### Init skill reads learning.json before generating a plan

```
When /praxis:init generates a new project plan:

1. Read learning.json
2. For this project's domain, check:

   METHOD SELECTION:
   a. What's the highest first_pass_rate method for this domain?
   b. Add a note to relevant tasks: "Preferred method: {method_id}
      (first_pass_rate: {rate} across {n} samples)"
   c. This is a RECOMMENDATION, not a requirement — the execute skill
      can use a different method if the task warrants it

   ANTI-PATTERN PREVENTION:
   a. Check anti_patterns[] for any matching this domain/task type
   b. Add prevention instructions to the task's notes field:
      "Known anti-pattern: {description}. Prevention: {prevention}"
   c. For high-severity anti-patterns: add to acceptance_criteria

   SKILL RECOMMENDATIONS:
   a. Check skill_effectiveness for this domain
   b. Auto-populate skills_recommended based on historical effectiveness
   c. If a skill has times_helped > 3 for this task type: promote to
      skills_required

   PLANNING STRUCTURE:
   a. Check planning_lessons[] for this domain
   b. Apply medium/high confidence lessons to milestone structure
      Example: "Content projects with front-loaded research complete
      faster" → ensure research milestone is order: 1

   ESTIMATION:
   a. Velocity multipliers already handle time estimates
   b. Learning adds METHOD-SPECIFIC estimation:
      "research-web-first takes 1.2x estimate but has 90% first-pass rate"
      "research-knowledge-first takes 0.8x estimate but has 60% first-pass rate"
      → User/agent can choose: speed vs. quality
```

### Execute skill reads learning.json before each task

```
When /praxis:execute picks up a task:

1. Read learning.json
2. For this specific task type:

   a. Check for preferred method → try it first
   b. Check for anti-patterns → add to pre-execution awareness
   c. Check for effective patterns → apply proactively
   d. Check skill effectiveness → invoke skills that have proven helpful

3. During execution:
   a. If you notice yourself falling into a known anti-pattern: STOP.
      Re-read the prevention strategy. Adjust approach.
   b. If a method isn't working after reasonable effort: check if an
      alternative method has better stats for this task type. Switch.

4. After execution:
   a. Log the method observation (Level 2)
   b. If this completes a project or hits the 10-task checkpoint:
      run pattern extraction (Level 3)
```

---

## Bootstrapping (Cold Start)

When learning.json is empty (first project), there's no historical data
to draw from. The system bootstraps as follows:

1. **Init:** Generate the plan using general best practices (no learning input)
2. **Execute:** Log everything from the first project — methods, outcomes,
   quality scores, skill usage
3. **After first project:** Run full pattern extraction. Even a single
   project generates useful signal about estimation accuracy, method
   effectiveness, and skill utility.
4. **Second project onward:** Learning data starts influencing plans.
   Quality should measurably improve by the third project.

The cold start period (projects 1-2) is expected to be lower quality.
This is acceptable and self-correcting.

---

## Anti-Pattern Library (Seed)

These are seeded from real failure observations. New entries will be
added by the system as it operates.

### AP-001: Phantom ID Reuse
```json
{
  "id": "ap-001",
  "description": "Using an ID (space_id, doc_id, property_id) from a previous session or memory without verifying it still resolves correctly",
  "context": "Any task involving MCP tools that take entity IDs as parameters",
  "severity": "high",
  "prevention": "Always list/search to verify an ID before using it in a write operation. Never trust IDs from memory, context, or previous sessions.",
  "detection": "Tool returns 'not found' or succeeds but the entity name doesn't match expectations"
}
```

### AP-002: Meta-Output Substitution
```json
{
  "id": "ap-002",
  "description": "Producing a document ABOUT doing the task instead of actually doing the task",
  "context": "Any task that requires execution (configuring settings, building code, creating accounts) — not tasks that ask for guides/docs",
  "severity": "high",
  "prevention": "Before writing output, check: does the task ask me to DO something or DESCRIBE something? If DO: the deliverable is the result of the action, not instructions for the action.",
  "detection": "Goal-drift check (quality.md Protocol 4): 'Did I produce what was asked for, or a guide about what was asked for?'"
}
```

### AP-003: Scope Reduction Without Flagging
```json
{
  "id": "ap-003",
  "description": "Silently reducing the scope of a task to something smaller/easier and marking as done",
  "context": "Tasks with quantitative requirements (word counts, item counts, coverage targets)",
  "severity": "medium",
  "prevention": "Always check quantitative acceptance criteria with actual measurements before marking done. If criteria can't be fully met, mark as partial — never as done.",
  "detection": "Evidence-based verification (quality.md Protocol 2): measure word count, section count, etc. against spec"
}
```

### AP-004: Target Substitution
```json
{
  "id": "ap-004",
  "description": "Operating on the wrong entity (wrong GA4 property, wrong Slack channel, wrong doc) while believing it's the right one",
  "context": "Tasks involving navigation to specific resources, especially in UIs with similar-looking entities",
  "severity": "high",
  "prevention": "After navigating to any resource, verify you're in the right place by reading the entity name/title/URL and comparing to the anchor statement. Screenshot before any modification.",
  "detection": "Pre-execution anchor includes target resource name. Post-navigation: verify name matches anchor."
}
```

### AP-005: Knowledge Substitution
```json
{
  "id": "ap-005",
  "description": "Writing from training data instead of actually researching, when the task requires current/verified information",
  "context": "Research tasks, fact-checking tasks, any task where currency of information matters",
  "severity": "medium",
  "prevention": "For research tasks: every factual claim must cite a source accessed during this execution. If writing from knowledge, explicitly flag it as 'from training data, not verified' and schedule a verification pass.",
  "detection": "Check: does the output cite specific sources? If not, it's likely knowledge substitution."
}
```

### AP-006: Premature Impossibility Declaration
```json
{
  "id": "ap-006",
  "description": "Declaring a task impossible or blocked without attempting it, based on reasoning about whether it would work rather than actually trying",
  "context": "Tasks involving tools, APIs, or capabilities the agent isn't sure about",
  "severity": "medium",
  "prevention": "The autonomy protocol requires minimum 3 different approaches before declaring blocked. 'I think this won't work' is not a valid blocker — 'I tried X, Y, Z and all failed because [specific errors]' is.",
  "detection": "Execution log shows < 3 tool calls before escalation"
}
```

### AP-007: Credential Cascade
```json
{
  "id": "ap-007",
  "description": "Adding or reconfiguring an MCP tool on a shared GCP/OAuth project revokes all existing refresh tokens, breaking every other tool that shares those credentials",
  "context": "Any time a new MCP server is added, an OAuth scope changes, or a GCP project's consent screen is modified. Affects all users in the org sharing that credential infrastructure.",
  "severity": "high",
  "prevention": "Before adding/modifying any MCP tool's OAuth config: (1) check if it shares a GCP project with other tools, (2) if yes, use a separate GCP project or client ID, (3) test in isolation before deploying org-wide. Never modify shared OAuth consent screens without understanding blast radius.",
  "detection": "Multiple unrelated tools suddenly return 'Permission denied' or 'invalid_grant' errors simultaneously, especially after a new tool was recently added."
}
```

### AP-008: Context Bloat Accumulation
```json
{
  "id": "ap-008",
  "description": "Configuration or context files (CLAUDE.md, project state, reference docs) grow unchecked over time, degrading quality in every session that loads them",
  "context": "Any system that loads context files on session start. CLAUDE.md files growing from 1KB to 13KB+ over weeks. Skill files with excessive inline content.",
  "severity": "medium",
  "prevention": "Enforce size limits on auto-loaded files. Use progressive disclosure: keep top-level files lean (<2KB), reference deeper docs only when needed. Periodically audit context file sizes. The execute skill should track total context loaded and warn if approaching limits.",
  "detection": "Context files exceed 200 lines or 3KB. Session quality noticeably degrades. Claude loses track of instructions given in the same session."
}
```

### AP-009: Source of Truth Confusion
```json
{
  "id": "ap-009",
  "description": "Fixing or modifying the wrong version of a codebase (e.g. editing the GitHub repo when the deployed version is an .mcpb bundle with different features)",
  "context": "Any project with multiple deployment artifacts: git repos, npm packages, .mcpb bundles, deployed instances. Especially common with MCP servers where the bundle may diverge from the source repo.",
  "severity": "high",
  "prevention": "Before any code fix: identify which artifact is actually deployed/running. Read the deployed version first, not the repo. Ask: 'Is the repo the source of truth, or has the deployed version diverged?' If unsure, check both and diff.",
  "detection": "Fix is applied but behavior doesn't change. The deployed artifact has features or code not present in the repo being edited."
}
```

### AP-010: Manifest-Handler Desync
```json
{
  "id": "ap-010",
  "description": "An MCP server or tool advertises capabilities in its manifest/registry that are not actually implemented, causing runtime failures when those tools are invoked",
  "context": "MCP servers with tools listed in plugin.json or tool descriptions that have no corresponding handler. Also applies to skills that reference tools or MCPs that don't exist in the current environment.",
  "severity": "medium",
  "prevention": "During pre-flight capability inventory: don't just check if a tool is listed — make a lightweight test call (list operation, health check) to verify it actually responds. Log any tools that are advertised but non-functional.",
  "detection": "Tool call returns 'not implemented', 'handler not found', or a generic error despite the tool appearing in the available tools list."
}
```

### AP-011: Symptom-Driven Debugging Loop
```json
{
  "id": "ap-011",
  "description": "Repeatedly trying plausible-sounding fixes without first diagnosing the root cause, leading to many failed attempts when the actual fix is simple but non-obvious",
  "context": "Debugging CSS rendering issues, API failures, configuration problems — any situation where the symptom is visible but the cause is not. A frontend project grain texture effect took 11+ failed attempts; the fix was one CSS property.",
  "severity": "medium",
  "prevention": "Before attempting ANY fix: (1) articulate a hypothesis for WHY the bug exists (the mechanism, not the symptom), (2) if you can't articulate the mechanism, STOP and investigate further before trying fixes, (3) after 3 failed attempts, mandatory root-cause analysis before continuing. See quality.md Protocol 7.",
  "detection": "More than 3 consecutive failed fix attempts for the same issue. Each attempt tries a different approach without explaining why the previous one failed."
}
```

### AP-012: Stale File Reference
```json
{
  "id": "ap-012",
  "description": "Working from an outdated version of a file because the file was updated externally (by another session, user, or tool) without the current session knowing",
  "context": "Collaborative work where multiple agents or humans edit the same files. Blog pipeline JS files edited in Slack then used by Claude from stale context. Config files updated in one session but referenced in another.",
  "severity": "high",
  "prevention": "Before using any file as input: check its modification time against the project's last_updated timestamp. If the file is newer than your last read, re-read it. For critical input files, always re-read from disk at execution time — never rely on a cached version from context.",
  "detection": "Output is based on outdated assumptions. Reviewer notices the input data doesn't match current state. File mtime is more recent than the execution start time."
}
```

### AP-013: Platform Resource Exhaustion
```json
{
  "id": "ap-013",
  "description": "The execution environment runs out of a shared resource (disk space, rate limit quota, memory) causing cascading failures across all tasks and sessions",
  "context": "Cowork VMs with fixed ~10GB disk that never clean up old sessions. Rate limits shared across concurrent sessions. 300+ accumulated sessions filling disk to 100%, causing bash failures, package install failures, and inability to write any files.",
  "severity": "high",
  "prevention": "Pre-flight environment check before every execution run: (1) check disk space (warn at 80%, halt at 95%), (2) estimate resource budget for planned tasks, (3) prefer lightweight execution strategies (don't install large packages if avoidable), (4) clean up temp files after each task.",
  "detection": "bash commands fail with 'No space left on device'. Package installs fail. File writes silently produce 0-byte files. Multiple unrelated operations fail simultaneously."
}
```

### AP-014: I/O Channel Conflict
```json
{
  "id": "ap-014",
  "description": "A library or tool assumes exclusive ownership of an I/O channel (stdout, stdin) that the runtime already uses for its own protocol, causing communication breakdown",
  "context": "MCP servers where libraries use console.log() (polluting stdout which MCP reserves for JSON-RPC). Interactive libraries like Telethon's client.start() that block stdin waiting for user input, hijacking it from MCP's transport layer.",
  "severity": "medium",
  "prevention": "When building or debugging MCP servers: (1) redirect all logging to stderr, never stdout, (2) never use interactive prompts in headless MCP code, (3) pre-configure all auth credentials so no runtime input is needed. When encountering MCP server crashes: check stdout pollution first.",
  "detection": "MCP server crashes immediately after a tool call with JSON parse errors. Server hangs waiting for input that will never come. Garbled responses mixing log output with JSON-RPC messages."
}
```

### AP-015: Silent Tool Degradation
```json
{
  "id": "ap-015",
  "description": "A tool or connector is present in the environment but non-functional due to being disabled, misconfigured, or shadowed by another tool — with no clear error signaling",
  "context": "Workast connector disabled in Claude Desktop with no notification. Claude Desktop routing Drive requests to built-in Anthropic connector instead of the custom Drive Tools extension. Tools that appear in the registry but silently fail or return empty results.",
  "severity": "medium",
  "prevention": "During capability inventory: (1) for each required tool, make a lightweight read/list call to verify it actually responds with real data, (2) if multiple tools serve the same function (e.g. two Drive connectors), explicitly specify which one to use, (3) log which tool actually handled each request.",
  "detection": "Tool calls succeed but return unexpected results (wrong format, empty data, data from wrong account). Task completes but output doesn't match expectations despite no errors."
}
```

---

## Maintenance

### learning.json size management

Over many projects, learning.json will grow. Management rules:

- **Methods:** Keep all methods indefinitely (they're small and high-value)
- **Anti-patterns:** Keep all (they're the system's institutional memory)
- **Effective patterns:** Keep all with medium/high confidence. Drop low
  confidence patterns after 90 days if not promoted.
- **Planning lessons:** Keep all with medium/high confidence. Drop low
  confidence after 90 days.
- **Skill effectiveness:** Keep all (small entries, high value)
- **Statistics:** Recalculate, don't accumulate raw data

### Manual curation

The user can edit learning.json directly to:
- Correct a pattern the system learned wrong
- Add patterns from their own experience
- Remove patterns that no longer apply
- Adjust confidence levels based on domain expertise

The `/praxis:update` skill should support:
- `/praxis:update learn "description"` — add a manual learning entry
- `/praxis:update forget ap-001` — remove an anti-pattern
- `/praxis:update review-learning` — display current learning state

---

## Integration Summary

```
┌──────────────┐     reads      ┌──────────────┐
│ /praxis:init │ ◄──────────── │learning.json │
│              │                │              │
│ Generates    │                │ Methods      │
│ better plans │                │ Anti-patterns│
│ over time    │                │ Patterns     │
└──────┬───────┘                │ Lessons      │
       │                        │ Skill data   │
       │ creates project        └──────▲───────┘
       ▼                               │
┌──────────────┐     writes     ───────┘
│/praxis:execute│ ─────────────►
│              │
│ Logs methods,│
│ outcomes,    │
│ quality data │
└──────────────┘
       │
       │ every 10 tasks or project completion
       ▼
┌──────────────┐
│   Pattern    │
│  Extraction  │
│  (Level 3)   │
└──────────────┘
```

The feedback loop:
1. Init generates a plan (using learning data if available)
2. Execute runs tasks, logging methods and outcomes
3. Pattern extraction derives insights from execution history
4. Init reads those insights for the next project
5. Each cycle, plans get better, execution gets smarter, failures get rarer
```
