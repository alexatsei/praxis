# Praxis Quality Loops Reference — v1.2.0

This document defines how Praxis uses iterative quality loops — derived from the
autoresearch methodology — to ensure outputs meet a high quality bar before being
marked as complete. It is the 6th reference document and governs the quality
*improvement* process, complementing `quality.md` which governs quality *verification*.

**Both `/praxis:init` and `/praxis:execute` read this reference.**
- Init uses it to generate quality criteria and gate tasks during plan creation
- Execute uses it to run quality loops before marking tasks as done

---

## The Core Problem This Solves

Many tasks are not complicated to *do* but are hard to do at *high quality*.
Building a skill, writing a config file, drafting department instructions — the
mechanics are straightforward. But the difference between "technically done" and
"actually good" is where most value is lost in autonomous execution.

Standard verification (quality.md) catches *wrong* outputs — drift, scope
reduction, hallucinated alternatives. Quality loops catch *mediocre* outputs —
things that are technically correct but don't meet the quality bar the user
would apply if they were doing it themselves.

**The insight from autoresearch:** Autonomous quality improvement works when you
give evaluators *observable facts to check*, not vague instructions to "make it
good." Diagnostic tools > behavioral rules. This principle governs everything
in this document.

---

## The Quality Loop Pattern

The core loop is domain-agnostic. It was proven on skill description optimization
(autoresearch v1-v3: 106 iterations, 56 KEEPs) and generalizes to any output type.

```
┌──────────────────────────────────────────────────────────┐
│                                                          │
│   1. DEFINE CRITERIA                                     │
│      Observable, binary, task-specific                   │
│                        │                                 │
│                        ▼                                 │
│   2. GENERATE OUTPUT                                     │
│      Produce the deliverable                             │
│                        │                                 │
│                        ▼                                 │
│   3. EVALUATE                                            │
│      Score against each criterion independently          │
│                        │                                 │
│               ┌────────┴────────┐                        │
│               │                 │                        │
│          ALL PASS          FAILURES FOUND                │
│               │                 │                        │
│               ▼                 ▼                        │
│   6. SHIP              4. DIAGNOSE                       │
│                            Why did each criterion fail?  │
│                                 │                        │
│                                 ▼                        │
│                        5. ITERATE                        │
│                            Fix diagnosed failures only   │
│                                 │                        │
│                                 └──────► back to 3       │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

### Critical rules

1. **Criteria are defined BEFORE generation, not after.** Defining criteria after
   seeing output leads to criteria that rationalize what was produced rather than
   what was needed.

2. **Evaluation checks criteria independently.** Don't ask "is this good?" Ask
   "does criterion 1 pass? does criterion 2 pass?" One at a time.

3. **Diagnosis names the specific failure mechanism.** "Criterion 3 failed" is
   not a diagnosis. "Criterion 3 failed because the introduction buries the key
   claim in paragraph 3 instead of leading with it" is a diagnosis.

4. **Iteration fixes only diagnosed failures.** Don't rewrite the whole output.
   Surgical fixes prevent regressions — changing what works to fix what doesn't.

5. **The loop has a maximum iteration count.** Quality loops are not unbounded.
   See §Iteration Limits below.

---

## Step 1: Defining Quality Criteria

This is the hardest and most important step. The quality loop only works as well
as the criteria defined upfront.

### The Criteria Quality Test

For each criterion, apply this three-part test:

```
1. OBSERVABLE: Can you point to a specific part of the output that
   demonstrates pass/fail? If the criterion requires "reading between
   the lines" or "overall impression," it's not observable enough.

2. BINARY: Is the answer unambiguously yes or no? If reasonable people
   could disagree on whether it passes, it's not specific enough.

3. INDEPENDENT: Can this criterion be evaluated without reference to
   other criteria? If criterion 3 is "better than criterion 2's
   output," it's not independent.
```

### Criteria Count: The Gaming Threshold

Cap at **3-6 criteria** per quality loop. Beyond 6, outputs start optimizing
for passing evals rather than genuine quality improvement — the generator
learns to parrot criterion language back at the evaluator instead of actually
getting better. If you have more than 6 things to check, group related
checks into composite criteria or split across sequential quality gates.

### Good vs Bad Criteria

```
BAD (subjective, vague, compound):
  ❌ "Skill description is clear and effective"
  ❌ "Config handles edge cases well"
  ❌ "Instructions are comprehensive and user-friendly"
  ❌ "Content is high quality"

GOOD (observable, binary, independent):
  ✅ "Skill description contains ≥1 concrete trigger phrase example"
  ✅ "Config file includes a value for every required field in the schema"
  ✅ "Instructions include a 'what to do if stuck' section"
  ✅ "Every factual claim in paragraph 2 cites a specific source"
```

### Criteria Generation by Task Type

Different task types need different kinds of criteria. The init skill should
generate criteria appropriate to the task type:

#### Skill Creation Tasks

```json
{
  "quality_loop": {
    "evaluator": "skill-evaluator-v3",
    "criteria_type": "skill_evaluation",
    "criteria": [
      "Trigger description contains ≥2 concrete example phrases",
      "Trigger description differentiates from confusable skills: {list}",
      "SKILL.md includes step-by-step workflow (not just guidelines)",
      "All referenced files exist and are non-empty",
      "No assumptions about tools/MCPs that may not be available"
    ],
    "test_corpus": [
      {"input": "example trigger message 1", "expected": "should_trigger"},
      {"input": "example trigger message 2", "expected": "should_trigger"},
      {"input": "confusable message", "expected": "should_not_trigger"}
    ]
  }
}
```

For skill creation, the existing `skill-evaluator-v3` is the primary evaluator.
Quality loops for skills MUST run the evaluator and pass before marking done.

#### Config / Schema Tasks

```json
{
  "quality_loop": {
    "evaluator": "schema_validation",
    "criteria_type": "config_validation",
    "criteria": [
      "JSON/YAML parses without errors",
      "All required fields present per schema definition",
      "No placeholder values (e.g. 'TODO', 'FIXME', 'xxx')",
      "Edge case: empty department has sensible defaults",
      "Edge case: department with no Notion/Drive links still generates valid config"
    ],
    "test_cases": [
      {"scenario": "Marketing department (full data)", "expected": "valid config with all fields populated"},
      {"scenario": "Legal department (no interview data)", "expected": "valid config with explicit gaps flagged"},
      {"scenario": "New employee with no context", "expected": "config still produces usable project setup"}
    ]
  }
}
```

#### Document / Guide Tasks

```json
{
  "quality_loop": {
    "evaluator": "persona_test",
    "criteria_type": "document_validation",
    "criteria": [
      "Document answers the 3 questions every reader has: what is this, why should I care, what do I do",
      "No jargon is used without inline definition or glossary reference",
      "Every action item is specific enough to execute without asking a follow-up question",
      "Document length is within ±20% of target word count"
    ],
    "personas": [
      {"name": "New employee", "context": "Day 1, no institutional knowledge", "key_question": "Can they follow step 1 without asking anyone?"},
      {"name": "Power user", "context": "6 months in, uses Claude daily", "key_question": "Does this add value beyond what they already know?"},
      {"name": "Skeptic", "context": "Thinks AI tools are overhyped", "key_question": "Does the document acknowledge limitations honestly?"}
    ]
  }
}
```

#### Code / Script Tasks

```json
{
  "quality_loop": {
    "evaluator": "execution_test",
    "criteria_type": "code_validation",
    "criteria": [
      "Script executes without errors on a clean environment",
      "Output matches expected format (validated programmatically)",
      "Error handling covers: missing input file, invalid input format, network timeout",
      "No hardcoded paths, API keys, or environment-specific values"
    ],
    "test_cases": [
      {"input": "valid input", "expected": "correct output"},
      {"input": "empty input", "expected": "graceful error message"},
      {"input": "malformed input", "expected": "specific error, not stack trace"}
    ]
  }
}
```

#### Content / Writing Tasks

```json
{
  "quality_loop": {
    "evaluator": "content_review",
    "criteria_type": "content_validation",
    "criteria": [
      "Opening sentence communicates the core value proposition",
      "Word count ≥{target} (measured, not estimated)",
      "≥{n} H2 sections with descriptive (not generic) headings",
      "Target keyword appears in title, first paragraph, and ≥2 H2s",
      "No unsupported claims — every assertion either cites a source or is explicitly flagged as opinion"
    ]
  }
}
```

---

## Step 3: Evaluation Architecture

### Single-Judge Evaluation (default)

For most tasks, a single evaluation pass is sufficient:

```
EVALUATE task output against criteria:
  For each criterion:
    1. Identify the specific part of the output relevant to this criterion
    2. State the observable evidence: "I see {X} in {location}"
    3. Verdict: PASS or FAIL
    4. If FAIL: one-sentence diagnosis of WHY it fails

  Result: {pass_count}/{total_count} criteria passed
```

### Adversarial Evaluation (high-stakes tasks)

For tasks tagged `priority: critical` or `priority: high`, or tasks producing
artifacts that will be used by many people (e.g., org-wide base plugin, department
instructions), use the 4-role architecture from autoresearch v2/v3.

**The bookend pattern (first + last):** Running adversarial evaluation on every
iteration is ~3x the evaluation cost per iteration. For a 5-iteration skill
creation loop, that's 15 evaluation passes instead of 5. To keep this practical,
adversarial tasks use a **bookend** approach:

```
Iteration 0 (first eval):    ADVERSARIAL  — sets high bar, catches shallow all-pass
Iterations 1 to N-1:         SINGLE-JUDGE — fast feedback for iterative fixing
Iteration N (ship decision): ADVERSARIAL  — confirms quality before marking done
```

This gives you 2 adversarial passes per loop instead of N, while still catching
the two failure modes adversarial is designed for: (1) the generator fooling a
friendly judge on first eval, and (2) accumulated fixes interacting to create
subtle regressions that a single judge would miss at ship time.

**Exception:** If the first adversarial evaluation returns all-pass, skip to
ship — no need for the second bookend. The ALL_PASS_CEILING convergence signal
handles this.

#### The 4-role architecture — from autoresearch v2/v3

The adversarial evaluation uses 4 distinct roles, each context-isolated as
separate subagent spawns. This architecture was proven across 106 iterations
(v1-v3) of the autoresearch skill evaluator optimization. The key principle:
**the agent that produces the output must NEVER evaluate it** — they share
priors, and roleplay ("now pretend to be critical") within a single context
window does not break the ceiling. Genuine blindness does.

**The 4 roles:**

```
ROLE 1: ORCHESTRATOR (the execute agent / parent)
  - Produces the task output
  - Drives the quality loop
  - Spawns all subagents
  - Resolves final verdicts from judge outputs
  - NEVER evaluates the output directly
  - Has full context of the project, DAG, iteration history

ROLE 2: EVALUATOR SUBAGENTS (context-isolated, spawned in parallel)
  - Evaluator A (advocate stance): finds evidence criteria PASS
  - Evaluator B (adversary stance): finds evidence criteria FAIL
  - Each receives ONLY: output artifact + criteria list + task context
  - Each does NOT see: the other evaluator's output, the orchestrator's
    context, prior iteration history, the generator's reasoning
  - Each produces: per-criterion evidence with specific citations

ROLE 3: PRIMARY JUDGE (context-isolated, spawned after evaluators return)
  - Receives: both evaluations A/B-RANDOMIZED (does not know which is
    advocate vs adversary) + the criteria list + the output artifact
  - For each criterion: decides which evaluation is more convincing
  - Produces: per-criterion verdict (PASS/FAIL) + score + reasoning
  - Does NOT see: which evaluation came from which stance, the
    orchestrator's context, iteration history

ROLE 4: ADVERSARY JUDGE (context-isolated, spawned after primary judge)
  - Receives: both evaluations + the primary judge's verdict + criteria
  - Checks for bias: did the primary judge systematically favor one
    evaluation? Did it default to "pass" on weak evidence? Did it
    penalize legitimate criticism as "unrealistic standard"?
  - Produces: confidence score (0.0-1.0), bias type if detected,
    reasoning
  - If confidence < 0.7: flag the verdict as unreliable, escalate
    to human review or re-run with fresh subagents
```

**The execution flow:**

```
ADVERSARIAL EVALUATION (4 subagent spawns per evaluation):

  Orchestrator (execute agent):
    │
    │  PHASE 1: EVALUATION (parallel)
    ├──┬── Spawns Evaluator A (advocate stance, context-isolated)
    │  │     "Here is an output and criteria. Find specific evidence
    │  │      that each criterion PASSES. Cite exact locations."
    │  │
    │  └── Spawns Evaluator B (adversary stance, context-isolated)
    │        "Here is an output and criteria. Find specific evidence
    │         that each criterion FAILS. Identify specific gaps."
    │
    │  PHASE 2: PRIMARY JUDGMENT (sequential, after both evaluators return)
    ├──── Spawns Primary Judge (context-isolated)
    │       Receives evaluations as "Evaluation A" and "Evaluation B"
    │       (randomly assigned — judge doesn't know which is advocate)
    │       "Here are two evaluations of the same output. For each
    │        criterion, which evaluation is more convincing? Decide
    │        PASS or FAIL based on strength of evidence, not stance."
    │
    │  PHASE 3: BIAS CHECK (sequential, after primary judge returns)
    └──── Spawns Adversary Judge (context-isolated)
            Receives: both evaluations (labeled) + primary verdict
            "Review this judge's verdict. Check for systematic bias:
             did it favor one evaluation over the other? Rate your
             confidence in the verdict's fairness (0.0-1.0)."

  Orchestrator resolves:
    - If adversary confidence ≥ 0.7: accept primary verdict
    - If adversary confidence < 0.7: flag for re-evaluation or
      human review. Log the bias type detected.
    - Apply primary judge's per-criterion PASS/FAIL as the result
    - Effective score = primary score × adversary confidence
```

**Why 4 roles instead of 2 or 3:**

The simpler advocate/adversary/resolution model (3 roles) has a subtle flaw:
the orchestrator runs the resolution step, but the orchestrator *produced the
output*. It has the same shared-priors problem as a single judge — it will
unconsciously favor the advocate's evidence because it aligns with what the
orchestrator intended. The 4-role model fixes this by making the Primary Judge
a separate, blind agent that doesn't know which evaluation defends the output
and which attacks it. The A/B randomization is critical — without it, the
judge knows "Evaluation A is the advocate" and anchors accordingly.

The Adversary Judge adds a second layer: even with A/B randomization, the
Primary Judge might show systematic bias (e.g., defaulting to PASS on
ambiguous evidence). The Adversary Judge catches this pattern across criteria
and produces a confidence score that gates the final verdict.

**What each role sees (the isolation matrix):**

```
                        Orchestrator  Eval-A  Eval-B  Judge  Adv-Judge
Output artifact              ✅         ✅      ✅      ✅       ✅
Criteria list                ✅         ✅      ✅      ✅       ✅
Task context                 ✅         ✅      ✅      ❌       ❌
Other evaluator's output     —          ❌      ❌      ✅*      ✅
Primary judge verdict        ✅         ❌      ❌      —        ✅
Iteration history            ✅         ❌      ❌      ❌       ❌
Generator reasoning          ✅         ❌      ❌      ❌       ❌
Evaluator stance labels      ✅         ❌      ❌      ❌*      ✅

* Judge sees both evaluations but they're A/B randomized — doesn't
  know which is advocate vs adversary
```

**Why this matters for quality loops specifically:** In autoresearch, this
architecture was evaluating two *different versions* of a skill (baseline vs
modified). In quality loops, we're evaluating a *single output* against
criteria. The adaptation works because the two evaluator stances (find-pass
vs find-fail) produce the same kind of opposing evidence that two different
skill versions would — they give the judge two perspectives to weigh without
knowing which one is "defending" the output.

**When to use adversarial evaluation:**
- Any task with `priority: critical` or `priority: high`
- Any task producing artifacts used by >5 people
- Any task where the first single-judge evaluation returned all-pass suspiciously
  quickly (< 30 seconds of evaluation for a complex output = likely shallow review)
- When the same task has failed and been re-executed (quality was already insufficient once)

**Cost summary for a typical adversarial loop (5-iteration skill creation):**

```
PER ADVERSARIAL EVALUATION:
  4 subagent spawns: 2 evaluators (parallel) + 1 primary judge + 1 adversary judge
  Wall-clock: ~2 sequential steps (evaluators parallel, then judges sequential)

WITHOUT bookend pattern:
  5 iterations × 4 subagent spawns = 20 agent invocations

WITH bookend pattern:
  2 adversarial evals × 4 spawns = 8 subagent invocations
  + 3 single-judge iterations × 0 spawns = 0 subagent invocations
  Total: 8 subagent spawns + 3 inline evals
  Savings: 60% fewer agent spawns, same quality gate at ship time

WALL-CLOCK TIME:
  Each adversarial eval ≈ 2x single-judge duration (two sequential phases)
  Bookend adds ~4 single-judge durations total (2 bookends × 2 phases each)
```

---

## Step 4: Diagnosis

When a criterion fails, the diagnosis must identify the **mechanism**, not just
the symptom. This mirrors the root-cause-first debugging protocol in quality.md
Protocol 7.

```
BAD DIAGNOSIS (symptom-level):
  "Criterion 'opening sentence communicates value proposition' failed."
  → This just restates the criterion. It doesn't help fix the output.

GOOD DIAGNOSIS (mechanism-level):
  "Criterion 'opening sentence communicates value proposition' failed because
   the opening sentence is a definition ('Acme is a project management tool...')
   rather than a value statement ('Acme helps teams ship 3x faster
   without drowning in process'). The value prop appears in paragraph 3."
  → This tells you exactly what to change and why.
```

### Diagnosis structure

```
DIAGNOSIS for criterion {N}:
  SYMPTOM: What the criterion checks for, and what was found instead
  MECHANISM: Why the output has this gap (e.g., "led with context instead of value")
  FIX: Specific, surgical change that addresses the mechanism
  RISK: What might regress if this fix is applied carelessly
```

The RISK field is critical — it prevents the fix from breaking something that
was working. This is the quality loop equivalent of regression testing.

---

## Step 5: Iteration

### Iteration rules

1. **Fix only diagnosed failures.** Do not rewrite sections that pass their criteria.
   Surgical fixes prevent regressions.

2. **One iteration addresses all current failures.** Don't fix one criterion per
   iteration — fix all failing criteria in a single pass, then re-evaluate.

3. **Track what changed.** Each iteration logs:
   ```
   ITERATION {n}:
     Criteria failed: [list]
     Changes made: [specific changes, not "improved the output"]
     Criteria fixed: [which ones now pass]
     Regressions: [which previously-passing criteria now fail, if any]
   ```

4. **If a fix causes a regression, revert the fix.** The autoresearch pattern
   proved this: KEEPs (net-positive changes) and REVERTs (net-negative) are
   equally important signals. A change that fixes criterion 3 but breaks
   criterion 1 is a REVERT, not progress.

5. **Simplification that maintains the score is a KEEP.** If you can remove
   complexity (instructions, sections, code paths) and the criteria pass rate
   holds, the output got better — simpler outputs are more robust and less
   likely to regress on future edits. Don't only add; prune.

6. **Park what you can't fix.** If diagnosis identifies a failure whose root
   cause is outside the scope of the current task (e.g., a missing upstream
   dependency, a design decision that would need to change), log it to the
   **parking lot** in the quality report rather than burning iterations on it.
   Parking lot items become follow-up tasks or notes for human review — they
   don't count against the pass/fail score for the current loop.
   ```
   PARKING LOT entry:
     Criterion: {which criterion can't pass}
     Root cause: {why it's out of scope for this task}
     What would need to change: {upstream dependency, architectural decision, etc.}
     Suggested follow-up: {new task, human decision, or design change}
   ```

### Mutation Strategies

When the iteration step needs to fix a diagnosed failure, choose from this
menu of mutation types. Cycling through strategies systematically prevents
the loop from getting stuck trying the same kind of fix repeatedly:

```
1. ADD INSTRUCTION    — Insert a specific directive addressing the failure
2. ADD ANTI-PATTERN   — "Do NOT do X" for a recurring mistake
3. ADD EXAMPLE        — Show what correct looks like for the failing criterion
4. REWORD             — Make an ambiguous instruction more explicit
5. REORDER            — Move a buried instruction higher (priority = position)
6. SIMPLIFY           — Remove complexity that's causing conflicts
7. REPLACE            — Swap a vague directive for a concrete one
```

If the last 2 iterations used the same strategy type (e.g., both were
ADD INSTRUCTION), force a different strategy on the next iteration. This
prevents the "keep adding rules" trap where the output grows bloated.

### Iteration Limits

Quality loops MUST have a maximum iteration count. Unbounded loops waste time
and can degrade output through over-editing.

```
DEFAULT LIMITS (by task type):
  Skill creation:    max 5 iterations
  Config/schema:     max 3 iterations (most issues are structural, not iterative)
  Document/guide:    max 4 iterations
  Code/script:       max 3 iterations (if tests don't pass in 3, rethink approach)
  Content/writing:   max 4 iterations

EARLY EXIT — convergence signals:
  Stop BEFORE hitting max iterations if the loop has clearly stalled:

  1. PLATEAU: Same criteria fail for 3 consecutive iterations despite
     different fix strategies → the remaining failures likely need a
     fundamentally different approach, not more iteration.
  2. CONSECUTIVE REVERTS: 3+ consecutive REVERTs (changes that regressed
     or had no effect) → the loop is churning, not converging.
  3. SAME-AREA CHURN: The same section/component has been modified 3+
     times without improving its criterion → stop editing it and park
     the issue.
  4. ALL-PASS CEILING: All criteria pass for 2 consecutive evaluations
     → confirmed quality. Ship immediately.

  On early exit, log the convergence signal that triggered it. This data
  feeds learning.json to calibrate future iteration limits.

ESCALATION at max iterations:
  If the output still has failing criteria after max iterations:
    1. Log which criteria couldn't be met and why
    2. Mark task as "done" with needs_human_review: true
    3. Include the iteration history in the execution log
    4. Note: "Quality loop reached max iterations ({n}). Remaining failures:
       {list}. These may require human judgment or a fundamentally different
       approach."
```

### The KEEP/REVERT Decision

After each iteration, compare the new output to the previous version:

```
SCORE COMPARISON:
  Previous: {n1}/{total} criteria passing
  Current:  {n2}/{total} criteria passing

  If n2 > n1:  KEEP (net improvement)
  If n2 == n1: KEEP only if the failing criteria are different (lateral progress)
               REVERT if the same criteria still fail (no progress, just churn)
  If n2 < n1:  REVERT (regression)
```

---

## Quality Gate Tasks in the DAG

When `/praxis:init` creates a project, certain task types automatically get a
quality gate dependency. The gate is a lightweight task that runs the quality
loop on the parent task's output.

### How init generates quality gates

```python
def should_add_quality_gate(task):
    """Determine if a task needs an explicit quality gate."""
    # Always gate these task types
    if task_produces_skill():
        return True, "skill_evaluation"
    if task_produces_config():
        return True, "config_validation"
    if task_produces_user_facing_doc():
        return True, "document_validation"

    # Gate high-priority tasks regardless of type
    if task["priority"] in ("critical", "high"):
        return True, "general_validation"

    # Gate tasks whose output feeds many downstream tasks
    downstream_count = count_dependents(task)
    if downstream_count >= 3:
        return True, "general_validation"

    # Don't gate simple/mechanical tasks
    return False, None
```

### Quality gate task structure

```json
{
  "id": "qg-{parent-task-id}",
  "title": "Quality gate: validate {parent task title}",
  "milestone_id": "{same as parent}",
  "type": "autonomous",
  "status": "pending",
  "depends_on": ["{parent-task-id}"],
  "estimated_minutes": 15,
  "resources": {
    "input_files": ["{parent task output files}"],
    "output_files": ["outputs/{pid}/quality-reports/{parent-task-id}-qr.md"],
    "skills_required": [],
    "skills_recommended": ["skill-evaluator-v3"]
  },
  "deliverable": "Quality report for {parent task title}",
  "acceptance_criteria": "All quality criteria pass, or remaining failures documented with needs_human_review flag",
  "quality_loop": {
    "evaluator": "{evaluator type}",
    "criteria": ["{generated from parent task type}"],
    "max_iterations": "{per task type default}",
    "adversarial": false
  }
}
```

### When NOT to add quality gates

- **Verification milestone tasks** — these ARE the final quality check; don't gate the gate
- **Research/data-gathering tasks** — quality of research is hard to define upfront;
  better to gate the artifact that uses the research
- **Tasks estimated at <15 minutes** — the gate would take longer than the task
- **Tasks producing intermediate outputs** consumed only by the next task — gate
  the final consumer instead

---

## Integration with Existing Protocols

### Relationship to quality.md

`quality.md` handles **verification** — did we do the right thing? (drift check,
evidence verification, scope check). `quality-loops.md` handles **quality
improvement** — is the right thing done well enough? They run in sequence:

```
Execute task
  → quality.md verification (Protocols 1-7): "Is this what was asked for?"
  → quality-loops.md loop (if gate exists): "Is this good enough?"
  → Mark as done (if both pass)
```

If quality.md verification fails (drift, wrong target, scope reduction), the
quality loop does NOT run — fix the fundamental correctness first.

### Relationship to learning.md

Quality loop outcomes feed into the learning system:

```python
# After quality loop completes, log to learning.json:
learning_entry = {
    "task_id": task_id,
    "quality_loop_ran": True,
    "iterations_needed": iteration_count,
    "criteria_count": len(criteria),
    "first_pass_rate": first_pass_passing / len(criteria),
    "final_pass_rate": final_passing / len(criteria),
    "adversarial_used": was_adversarial,
    "adversary_judge_confidence": float_or_null,
    "adversary_judge_bias_detected": "none | systematic_pass | systematic_fail | anchoring",
    "primary_judge_agreement_with_single": float_or_null,
    "escalated_to_human": needs_human_review,
    "exit_trigger": "ALL_PASS_CEILING | PLATEAU | CONSECUTIVE_REVERTS | SAME_AREA_CHURN | MAX_ITERATIONS",
    "mutation_strategies_used": [list of strategy types per iteration],
    "parking_lot_items": count_of_parked_issues,
    "re_validation_triggered": bool,
    "re_validation_found_regression": bool,
    "criteria_that_failed_repeatedly": [list],
    "effective_fixes": [list of fix descriptions that worked]
}
```

Over time, this data reveals:
- Which task types need more iterations (inform init's iteration limits)
- Which criteria consistently fail (improve criteria generation or task specs)
- Which fix patterns work (inform future iteration strategies)
- Whether adversarial evaluation catches things single-judge misses (justify the cost)

### Relationship to resilience.md

Quality loop failures are NOT resilience failures. A quality loop that reaches
max iterations without all criteria passing is a **quality escalation**, not a
task failure. The task produced output; the output just needs human review.

```
resilience.md handles: "The task couldn't execute at all"
quality.md handles:    "The task executed but produced the wrong thing"
quality-loops.md:      "The task produced the right thing, but not well enough"
```

### Relationship to autonomy.md

Quality loops respect the autonomy protocol. The loop runs autonomously — it
does not ask the user for help mid-loop. If the loop can't resolve a quality
issue after max iterations, it escalates via `needs_human_review`, following
the same pattern as autonomy.md Rule 4 (partial value over full block).

---

## Integration with Execute Skill

The execute skill integrates quality loops into its pipeline at Step 2c
(Post-Execution Verification):

```
For each task with a quality_loop field:

  AFTER quality.md verification passes:

  1. LOAD CRITERIA from task.quality_loop.criteria
  2. SET iteration_count = 0, max_iterations = task.quality_loop.max_iterations
  3. DETERMINE eval_mode:
     - If task.quality_loop.adversarial == true → use BOOKEND pattern
       (adversarial on first eval + ship eval, single-judge in between)
     - Else → single-judge throughout

  4. EVALUATE (first pass):
     - If bookend: run ADVERSARIAL evaluation (4-role: evaluator pair →
       primary judge → adversary judge. See §The 4-role architecture)
     - Else: run single-judge evaluation (inline, no subagent spawns)
     - Score each criterion: PASS or FAIL with diagnosis

  5. IF all criteria pass → SHIP (mark done, log quality metrics)
     (No second bookend needed — first adversarial already confirmed quality)

  6. IF failures exist AND iteration_count < max_iterations:
     a. Check convergence signals → EARLY EXIT if triggered (see §Iteration Limits)
     b. Diagnose each failure (mechanism, not symptom)
     c. Pre-flight: "If I apply fix X, which passing criteria might regress?"
        If the answer is non-empty, consider a different mutation strategy.
     d. Choose mutation strategy from the menu (see §Mutation Strategies) —
        avoid repeating the same strategy type as the last 2 iterations
     e. Apply surgical fixes (only to failing criteria)
     f. Log iteration: strategy used, changes made, criteria fixed, regressions
     g. EVALUATE (mid-loop):
        - Always single-judge, even for bookend tasks (fast feedback)
     h. Check for regressions → REVERT if net-negative
     i. iteration_count += 1
     j. IF all criteria pass AND bookend task:
        → run final ADVERSARIAL evaluation (full 4-role) before shipping
        → if primary judge finds failures single-judge missed: continue loop
        → if adversary judge confidence < 0.7: flag for re-eval or human review
        → if all pass with confidence ≥ 0.7: SHIP
     k. IF all criteria pass AND NOT bookend: → SHIP
     l. IF failures remain: → back to step 6

  6b. IF iteration_count reaches 3 AND prior iterations had KEEPs:
      Run a FULL RE-VALIDATION — re-evaluate ALL criteria from scratch,
      not just the ones that were failing. Multiple accumulated fixes can
      interact in unexpected ways. If re-validation reveals a regression
      that was missed, diagnose and address it before continuing.

  7. IF failures exist AND iteration_count >= max_iterations:
     a. Mark task done with needs_human_review: true
     b. Log remaining failures and iteration history
     c. Generate quality report at outputs/{pid}/quality-reports/
```

---

## Integration with Init Skill

The init skill generates quality loop configurations during plan creation:

```
For each task in the generated plan:

  1. Determine if task needs a quality gate (see §Quality Gate Tasks)

  2. If yes:
     a. Identify task type (skill, config, document, code, content)
     b. Generate criteria appropriate to the task type (see §Criteria by Type)
     c. Set evaluator type and max_iterations from defaults
     d. If priority is critical/high: set adversarial: true
     e. If the user provided quality criteria during goal capture: incorporate them
     f. Add quality_loop field to the task
     g. Optionally create an explicit quality gate task in the DAG

  3. PROMPT the user during goal capture (Step 1):
     "What does 'good enough' look like for this project's outputs?
      For example: 'Skills should route correctly 95% of the time' or
      'Configs should handle all edge cases without manual fixes' or
      'Documents should be usable by someone with no prior context.'"

     The answer becomes the project-level quality standard that informs
     per-task criteria generation.
```

### The quality criteria prompt

This is the single most important addition to the init flow. Without it, quality
loops use generic criteria that may not match the user's actual quality bar.

The prompt should be specific and grounded:

```
DON'T ASK: "What quality level do you want?"
           → This gets vague answers ("high quality")

DO ASK:    "If you were reviewing this output yourself, what specific things
            would you check? What would make you send it back for revision?"
           → This gets observable criteria ("I'd check that every skill has
              at least 2 trigger examples and doesn't overlap with existing skills")
```

If the user can't articulate criteria (common and fine), the init skill generates
reasonable defaults based on task type and domain, and notes them for the user to
review before execution begins.

---

## Quality Reports

Quality gate tasks produce a quality report as their deliverable. Reports are
stored at `outputs/{pid}/quality-reports/{task-id}-qr.md`.

```markdown
# Quality Report: {task title}

**Task:** {task-id}
**Evaluator:** {evaluator type}
**Adversarial:** {yes/no}
**Iterations:** {count}/{max}
**Result:** {ALL PASS | PASSED WITH REVIEW | ESCALATED}

## Criteria Results

| # | Criterion | Result | Notes |
|---|-----------|--------|-------|
| 1 | {criterion text} | ✅ PASS | {evidence} |
| 2 | {criterion text} | ✅ PASS (iteration 2) | {originally failed: reason. Fixed: how} |
| 3 | {criterion text} | ❌ FAIL (escalated) | {diagnosis. Why it couldn't be fixed in {max} iterations} |

## Iteration History

### Iteration 1
- Failed: criteria 2, 3
- Changes: {specific changes}
- Result: criterion 2 now passes, criterion 3 still fails

### Iteration 2
- Failed: criterion 3
- Changes: {specific changes}
- Result: criterion 3 still fails — root cause is {X}, which requires {Y}

## Parking Lot

| Criterion | Root Cause | What Would Need to Change | Suggested Follow-up |
|-----------|-----------|--------------------------|-------------------|
| {criterion} | {why it's out of scope} | {upstream change needed} | {new task or human decision} |

## Convergence

**Exit trigger:** {ALL_PASS_CEILING | PLATEAU | CONSECUTIVE_REVERTS | SAME_AREA_CHURN | MAX_ITERATIONS}
**Iterations used:** {n}/{max}

## Recommendation

{If escalated: specific guidance for human reviewer on what to look at}
{If all pass: confirmation that output meets quality bar}
{If parking lot items exist: which follow-up tasks should be created}
```

---

## The Autoresearch Hierarchy (Reference)

From 106 iterations across autoresearch v1-v3, the proven hierarchy of what
makes evaluation criteria effective:

```
MOST EFFECTIVE (use these):
  1. Concrete diagnostic facts — "count the H2 sections" not "check structure"
  2. Worked examples — show what pass vs fail looks like
  3. Form constraints — "must be ≥N words" or "must include X section"

LESS EFFECTIVE (use sparingly):
  4. Abstract guidance — "ensure clarity" (too subjective for autonomous eval)
  5. Evaluative concepts — "professional tone" (judge shares generator's priors)

INEFFECTIVE (avoid):
  6. Behavioral mandates — "always do X" (gets ignored or over-applied)
  7. Prescriptive numbers without rationale — "exactly 5 examples" (arbitrary)
```

This hierarchy should inform how init generates criteria and how execute
evaluates outputs. When writing criteria, always prefer level 1-3 formulations.
If you find yourself writing level 4-5 criteria, try to make them more concrete.
If you can't, tag them `"needs_human_review": true` — these criteria genuinely
need human judgment.

---

## Quick Reference: Quality Loop Checklist

```
BEFORE EXECUTION (init generates these):
□ Quality criteria defined for this task type
□ Criteria pass the three-part test (observable, binary, independent)
□ Max iteration count set per task type
□ Evaluator type selected (single-judge or adversarial)
□ Test corpus / personas / test cases defined if applicable

DURING QUALITY LOOP (execute runs these):
□ Each criterion evaluated independently with evidence
□ Failed criteria diagnosed at mechanism level (not symptom)
□ Pre-flight check: "will this fix regress passing criteria?"
□ Mutation strategy chosen from menu (not repeating last 2)
□ Fixes are surgical — only address diagnosed failures
□ Each iteration logged: strategy used, changes, fixed criteria, regressions
□ REVERT if net-negative (fewer criteria passing than before)
□ Simplification that holds score = KEEP
□ Unfixable issues moved to parking lot (not burned on)
□ Check convergence signals each iteration — early exit if stalled
□ Re-validate all criteria after 3rd iteration with accumulated KEEPs
□ Stop at max iterations — don't loop forever

AFTER QUALITY LOOP:
□ Quality report generated at outputs/{pid}/quality-reports/
□ Quality metrics logged to learning.json (including exit trigger + strategies)
□ Parking lot items converted to follow-up tasks or human review notes
□ If escalated: needs_human_review flagged with specific guidance
□ If all pass: task marked done with quality loop data in execution log
```
