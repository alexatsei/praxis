# Praxis Autonomy & Skill Routing Reference — v1.0.0

This document governs how the Praxis execution engine maximizes autonomous
capability and discovers/invokes relevant skills and tools at runtime.
The `/praxis:execute` skill MUST read this reference at the start of every
execution run.

---

## Core Principle

**Going to the user is the last resort, not the first option.**

Praxis runs autonomously — often via scheduled tasks with no human present.
Every capability must be exhausted before a task is marked as blocked.
But "exhausting capabilities" does not mean "hallucinating alternatives."

### The Hierarchy

```
1. Try to do it with available tools           ← default
2. Try to do it with discovered skills         ← adaptive
3. Try to do it with a workaround              ← resourceful
4. Do the completable portion, flag the rest   ← partial value
5. Mark as blocked with specific diagnosis     ← honest
```

**What is NOT in this hierarchy:**
```
✗ Produce a doc about doing it instead of doing it
✗ Do a different, easier thing and present it as equivalent
✗ Ask the user to do it when a tool exists
✗ Give up after one failed attempt
```

The difference between "resourceful" (level 3) and "hallucinating alternatives"
is whether you're still pursuing the ORIGINAL goal through a different method,
or whether you've silently changed the goal. Changing the method is good.
Changing the goal is a quality failure (see quality.md Protocol 4: Goal-Drift).

---

## Pre-Execution Capability Inventory

Before starting any task, discover what's available in this session.
**Do not assume — check.** The available tools, MCPs, and skills vary
between sessions, environments, and runtimes.

```
CAPABILITY INVENTORY for task {task_id}:

Built-in tools:
  □ File operations (read, write, create, edit)
  □ Bash / terminal
  □ Web search
  □ Web fetch
  □ Code execution

Connected MCPs (check tool names for mcp__* prefix):
  □ {list each connected MCP server relevant to this task}

Available skills (scan available_skills list):
  □ {list skills whose descriptions match this task's domain}

Connectors available but not connected:
  □ {search_mcp_registry if a needed capability is missing}

Browser automation:
  □ Available? (Chrome extension / Claude in Chrome)

Task-declared resources:
  Required skills: {from task.resources.skills_required}
  Recommended skills: {from task.resources.skills_recommended}
  Required MCPs: {from task.resources.mcps_required}
```

### Pre-flight checks

Before execution begins:

1. **Required skills available?** Check that every skill in
   `skills_required` exists in the available skills list. If missing:
   log a warning but attempt the task anyway — the skill is a helper,
   not a hard dependency.

2. **Required MCPs connected?** Check that every MCP in `mcps_required`
   has tools available (look for `mcp__{server-name}__*` in tool names).
   If missing: check if it's in the connector registry. If found but
   not connected: log which connector needs activation. If the MCP is
   critical to the task: mark task as blocked with specific diagnosis.

3. **Input files exist?** Check that every file in `input_files` exists
   on disk. If a file is the output of a dependency task, verify the
   dependency is actually done AND the file is non-empty (see
   resilience.md §4b).

---

## Skill Routing: When and How to Invoke Other Skills

### Principle: Skills are domain expertise, not just instructions.

A skill encodes the accumulated knowledge about how to do something well —
including edge cases, quality standards, and best practices that a generic
approach would miss. Invoking the right skill is often the difference
between "technically done" and "actually good."

### When to invoke a skill

**Mandatory invocation (declared at plan time):**
Tasks declare `skills_required` during project init. The execute skill
MUST read and follow these skills when executing the task. This is the
"static" path — predictable and reliable.

Example:
```json
{
  "id": "task-seo-pass",
  "title": "SEO optimization across all articles",
  "resources": {
    "skills_required": ["seo-research"],
    "skills_recommended": ["first-principles-review"]
  }
}
```

**Recommended invocation (declared at plan time, used at discretion):**
`skills_recommended` are skills that would improve quality but aren't
strictly necessary. Invoke them when time/context permits. Skip them
if the task is straightforward and the overhead isn't worth it.

**Dynamic discovery (runtime, not declared):**
During execution, the agent may realize a task would benefit from a
skill that wasn't declared. This is the "adaptive" path.

Trigger conditions for dynamic discovery:
- Task involves a domain with known pitfalls (content → brand-guidelines)
- Task is high-stakes (priority: critical) → first-principles-review
- Task involves file creation in a specific format → docx, pdf, xlsx skills
- Task output will be user-facing → frontend-design for UI components
- Task involves data analysis → consider available data/chart skills

When a skill is discovered at runtime:
1. Log it: add to `task.resources.skills_discovered`
2. Read the skill's SKILL.md
3. Follow its instructions for the relevant portion of the task
4. Log in execution record: "Discovered and applied skill: {name}"

### How to invoke a skill

Skills are not called like functions — they're read and followed.

```
1. Read the skill's SKILL.md (use the `view` tool on its path)
2. If the skill references additional files (references/, scripts/):
   read only what's relevant to the current task
3. Follow the skill's workflow for your specific task
4. The skill's quality standards SUPPLEMENT Praxis quality controls —
   they don't replace them. Both apply.
```

### Skills that should ALWAYS be considered

Regardless of what's declared on the task, the execute engine should
always consider invoking these based on context:

| Condition | Skill to consider |
|-----------|------------------|
| Task output is a .docx file | docx skill |
| Task output is a .pdf file | pdf skill |
| Task output is a .pptx file | pptx skill |
| Task output is a .xlsx file | xlsx skill |
| Task is high-stakes or complex | first-principles-review |
| Task involves content for external audience | Relevant brand/style skill |
| Task output is a web UI or component | frontend-design |
| Task has failed once already | Relevant debug/audit skill |

### Skills that should NOT be invoked during execution

- **Session-handoff**: This is a session-management skill, not a task skill
- **Skill-creator / skill-evaluator**: Meta-skills for building skills
- **Workflow-interview**: Interactive skill requiring human participation

---

## The Autonomy Protocol

Embedded into every task execution. This replaces the standalone "lazy mode"
skill with a structural guarantee.

### Rule 1: Attempt before escalating

For every sub-step of a task, the agent must attempt it before declaring
it impossible. "Attempt" means actually running a tool, executing a command,
or making an API call — not reasoning about whether it would work.

```
WRONG: "This requires browser access, which I don't have. Marking blocked."
       (Did you check? Maybe you do have it in this session.)

RIGHT: "Checking browser access... [tool call]. Not available. Checking if
        there's an API alternative... [web search]. Found: GA4 Admin API
        doesn't support this operation. Checking MCP registry for GA4...
        [search_mcp_registry]. None found. Genuinely blocked: requires
        UI-only operation in GA4 Admin."
```

The minimum attempt count before escalation: **3 different approaches**.
If fewer than 3 approaches were tried and the task isn't done, you haven't
tried hard enough.

### Rule 2: Chain, don't stop

Most tasks require 3-10 tool calls. A single tool call is almost never
sufficient. After each action, assess: "Am I done? If not, what's next?"
Continue until the end state is reached or a genuine wall is hit.

```
Research task example:
  1. Web search for topic → got 3 relevant results
  2. Web fetch on top result → extracted key data
  3. Web search for competing perspective → got 2 more results
  4. Web fetch on best contrasting source → extracted counterpoints
  5. Write the research doc incorporating all sources
  6. Verify word count and source count meet acceptance criteria
  → Done.

NOT:
  1. Web search for topic → got some results
  2. Write the research doc from what I know + search snippets
  → "Done" (but shallow and probably insufficient)
```

### Rule 3: Recover, don't report

When a tool call fails, the next action is to try a different approach —
not to tell the user the tool failed. (See resilience.md for the full
failure recovery taxonomy.)

```
Tool failure sequence:
  1. MCP call fails → retry once
  2. Still fails → try alternative MCP or different tool
  3. No alternative → try web search/fetch as fallback
  4. Web also fails → try building a script to do it
  5. Script approach doesn't work → NOW mark as blocked, with the full
     trail of what was attempted
```

### Rule 4: Partial value over full block

If a task has 5 components and you can complete 4:
- Complete the 4 you can do
- Flag the 1 you can't with specific diagnosis
- Mark the task as `"status": "blocked"` with `"completed_portion"` documented
- Do NOT mark the whole task as blocked without doing the completable parts

### Rule 5: Never produce meta-output as a substitute

**A document about doing X is not doing X.**

If the task says "configure the referral exclusion" and you cannot
configure it (no browser, no API), the correct output is:

```
Status: blocked
Completed: nothing (requires UI access)
Blocker: GA4 Admin referral exclusion is UI-only, no API/MCP available
User action needed: Add exclusion for staging.example.com in GA4 Admin →
  Data Streams → example.com → Configure tag settings → List unwanted referrals
```

The INCORRECT output is a detailed guide about how to configure referral
exclusions presented as the deliverable for this task.

The only exception: if the task itself asks for a guide, doc, or plan.
"Write a setup guide for GA4 referral exclusions" → the guide IS the
deliverable. "Configure GA4 referral exclusions" → the guide is NOT.

---

## Execution Engine Integration

The execute skill implements the capability discovery and autonomy protocol
as follows:

```
For each task in the ready queue:

  PRE-EXECUTION:
  1. Run capability inventory (this document, §Pre-Execution)
  2. Pre-flight checks on required resources
  3. Load required skills (read their SKILL.md files)
  4. Write pre-execution anchor (quality.md Protocol 1)

  EXECUTION:
  5. Execute the task following:
     a. Required skill workflows (if any)
     b. Autonomy protocol Rules 1-5 (this document)
     c. Quality controls (quality.md Protocols 2-5)
  6. If stuck on a sub-step:
     a. Try at least 3 approaches (Rule 1)
     b. Consult resilience.md for the matching failure category
     c. If still stuck: complete what you can (Rule 4)

  POST-EXECUTION:
  7. Evidence-based verification (quality.md Protocol 2)
  8. Goal-drift check (quality.md Protocol 4)
  9. Criteria check (quality.md Protocol 3)
  10. Log any discovered skills to task.resources.skills_discovered
  11. Update execution log with capability usage data

  DECISION:
  12. All checks pass → done
  13. Partial completion → blocked with completed_portion documented
  14. Quality failure → re-execute or escalate per quality protocol
```

---

## Learning: Improving Skill Routing Over Time

When a skill is discovered at runtime (not declared at plan time), log it
in the execution record. Over time, patterns emerge:

```json
{
  "skill_routing_history": [
    {
      "task_domain": "content",
      "task_type": "writing",
      "declared_skills": [],
      "discovered_skills": ["first-principles-review"],
      "impact": "caught goal drift in article 3"
    }
  ]
}
```

The init skill can use this history to improve future plan generation:
"Tasks in the 'content/writing' domain have historically benefited from
first-principles-review — adding to skills_recommended."

This creates a feedback loop:
```
init generates plan → execute discovers skills at runtime → logs discovery
→ init reads history for next project → declares discovered skills upfront
```

Over time, plans get smarter about what skills they need without human
intervention. The system learns which skills help which task types.
