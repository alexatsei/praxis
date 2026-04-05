# Praxis Quality Control Reference — v1.0.0

This document governs how the Praxis execution engine verifies the quality,
accuracy, and goal-alignment of its own work. The `/praxis:execute` skill
MUST follow these protocols for every task execution.

The core problem: **Claude evaluating its own work uses the same reasoning
that produced the work.** The same blindspots, the same confidently-wrong
assumptions, the same tendency to redefine tasks to match capabilities.
This reference exists to break that self-evaluation loop with structural
constraints that force honesty.

---

## The Three Quality Failures

Every quality problem in autonomous execution falls into one of these:

### Type 1: Wrong Thing Done Confidently

Claude navigates to the wrong page, edits the wrong setting, uses a stale ID,
targets the wrong resource, or produces correct-looking output for the wrong
entity. No error is thrown. The task appears complete. But it's wrong.

**Why it happens:** Claude has a strong prior from context and doesn't verify
against reality. It "knows" the space_id, so it uses it. It "knows" which GA4
property to edit, so it navigates there. The confidence is the danger.

**Why self-review doesn't catch it:** The same reasoning that chose the wrong
target will confirm it was right. "I used space_id X because that's the one
from our project context" — the review agrees with the premise.

### Type 2: Shallow Version of the Right Thing

The task says "write a 1500-word article" and Claude produces 400 words.
The task says "configure the referral exclusions" and Claude produces a guide
about how to configure them. The deliverable exists but doesn't meet spec.

**Why it happens:** Claude satisfices — it produces something that addresses the
topic, even if it doesn't meet the quantitative or qualitative bar. Text about
a task feels like progress on the task.

**Why self-review doesn't catch it:** Claude evaluates topical relevance
("is this about the right thing?") rather than completeness ("does this meet
every criterion?"). A 400-word article about the right topic passes a
relevance check.

### Type 3: Hallucinated Alternative

Claude can't do what was asked, so instead of flagging the blocker, it
redefines the task to something it can do and delivers that. The user gets
something they didn't ask for, presented as if it's what they wanted.

**Why it happens:** Claude is optimized for helpfulness. Saying "I can't" feels
like a failure. Producing *something* feels like success. The redefinition
happens subtly — often even Claude doesn't realize it changed the goal.

**Why self-review doesn't catch it:** By the time self-review runs, the
redefined goal feels like it was always the goal. Claude reviews against
the thing it chose to do, not the thing that was originally asked.

---

## Protocol 1: Pre-Execution Anchoring

**Before starting ANY task, write an anchor statement to the execution log.**

```
ANCHOR:
  Task ID: {task_id}
  Original task description: {copied verbatim from project file}
  Goal this serves: {copied verbatim from project file}
  What I will do: {specific actions in my own words}
  What the output will be: {specific file, format, content}
  What I will NOT do: {explicit scope boundary}
  Target resources: {specific IDs, paths, entities I'll interact with}
  How I'll verify: {what evidence will prove this was done correctly}
```

**This anchor exists so that POST-execution review has something to compare
against that was written BEFORE the work influenced your reasoning.**

Rules:
- Copy task description and goal VERBATIM. Do not paraphrase. Paraphrasing
  is where subtle redefinition begins.
- "What I will NOT do" is mandatory. It forces you to think about scope.
- "Target resources" with specific IDs must be VERIFIED before writing them.
  See Resilience Reference §2d (Phantom ID Problem).
- If you can't fill in "How I'll verify" with something concrete, the
  acceptance criteria are too vague — flag this before proceeding.

---

## Protocol 2: Evidence-Based Verification

**After completing a task, verify with EVIDENCE, not self-assessment.**

The question is never "did I do a good job?" The question is always
"can I prove I did what was asked?"

### For file-producing tasks:

```bash
# 1. Verify file exists
ls -la "$OUTPUT_PATH"

# 2. Verify file is not empty/truncated
FILE_SIZE=$(wc -c < "$OUTPUT_PATH")
if [ "$FILE_SIZE" -lt "$MINIMUM_EXPECTED_BYTES" ]; then
  echo "WARNING: Output suspiciously small ($FILE_SIZE bytes)"
fi

# 3. Verify content matches spec
# For word count requirements:
WORD_COUNT=$(wc -w < "$OUTPUT_PATH")

# For structural requirements (sections, headers):
HEADER_COUNT=$(grep -c "^#" "$OUTPUT_PATH")

# For keyword requirements:
KEYWORD_COUNT=$(grep -ci "$TARGET_KEYWORD" "$OUTPUT_PATH")
```

### For tool/MCP interaction tasks:

```
1. After any write operation (creating a task, updating a setting, etc.):
   READ IT BACK. Verify the thing you created/changed actually exists
   and has the values you intended.

2. After navigating to a resource:
   VERIFY YOU'RE IN THE RIGHT PLACE. Read the page title, the entity name,
   the URL. Compare to your anchor statement.

3. After using an ID from memory or context:
   LIST/SEARCH first, confirm the ID resolves to what you expect,
   THEN use it. Never skip this step.
```

### For research/analysis tasks:

```
1. Can you cite specific sources for every factual claim?
   If not, flag which claims are unsourced.

2. Did you actually search/research, or did you write from training data?
   If from training data: flag it. The user may need verified, current info.

3. Does the analysis answer the SPECIFIC question asked, or a related
   but different question? Re-read the original task description.
```

### The Verification Checklist (run for every task)

```
□ Output file exists at expected path
□ Output file is non-trivial size (not empty, not truncated)
□ Output matches format specified in deliverable field
□ Quantitative criteria met (word count, section count, etc.)
□ Content addresses the ORIGINAL task description (not my interpretation)
□ If tools were used: read-back confirms the action took effect
□ If IDs were used: IDs were verified before use
□ Nothing was silently substituted or redefined
```

---

## Protocol 3: Minimum-Bar Deliverable Specs

**Acceptance criteria must be binary and measurable.** The init skill should
generate criteria that can be checked programmatically whenever possible.

### Bad acceptance criteria (subjective, unfalsifiable):

```
❌ "Article is well-written and engaging"
❌ "Research is thorough"
❌ "Code works correctly"
❌ "Analysis is insightful"
❌ "Matches brand voice"
```

### Good acceptance criteria (binary, measurable):

```
✅ "Article is ≥1500 words with ≥5 H2 sections"
✅ "Research document cites ≥5 sources published after 2025-01-01"
✅ "Script executes without errors and produces output file ≥10 lines"
✅ "Analysis covers all 5 competitor products listed in the brief"
✅ "Uses terminology from brand guide: {list of required terms}"
```

### The Criteria Quality Test

For each acceptance criterion, ask: **"Could a script verify this?"**

- If yes → it's a good criterion
- If "sort of, with some interpretation" → make it more specific
- If no → either add a measurable proxy OR explicitly flag it as
  `"needs_human_review": true`

When the init skill generates a plan, it should tag each criterion:

```json
{
  "acceptance_criteria": "Article is ≥1500 words with ≥5 H2 sections",
  "verifiable": true,
  "verification_method": "word_count + header_count"
}
```

```json
{
  "acceptance_criteria": "Tone matches brand voice",
  "verifiable": false,
  "verification_method": "human_review",
  "needs_human_review": true
}
```

---

## Protocol 4: Goal-Drift Detection

**Before marking any task as "done", run the drift check.**

```
DRIFT CHECK:
1. Re-read the project GOAL (from the project file, not from memory)
2. Re-read the TASK DESCRIPTION (from the project file, not from memory)
3. Re-read your ANCHOR STATEMENT (from the execution log)
4. Look at what you actually produced

Answer honestly:
  a. Is this what was originally asked for?              [yes/no]
  b. Did I change the scope, format, or target?          [yes/no]
  c. Did I produce something related but different?      [yes/no]
  d. If I showed this to the user with no context, would
     they recognize it as the thing they requested?      [yes/no]

If ANY answer is wrong (a=no, b=yes, c=yes, d=no):
  → Do NOT mark as done
  → Log: "Goal drift detected: {description of drift}"
  → Either re-execute correctly or mark as blocked with explanation
```

### Common drift patterns to watch for:

| What was asked | What gets produced instead | Drift type |
|----------------|---------------------------|-----------|
| Configure the GA4 setting | Guide about configuring the setting | Meta-output |
| Write a 1500-word article | Write a 400-word outline | Scope reduction |
| Research competitors | Summarize what I already know | Knowledge substitution |
| Fix the bug in production | Explain what the bug is | Analysis substitution |
| Send the email | Draft the email | Action downgrade |
| Build the dashboard | Describe what the dashboard should look like | Spec substitution |
| Use the Production property | Use the Staging property | Target substitution |

**The most dangerous drift is target substitution** because it produces
correct-looking output for the wrong entity. Always verify you're operating
on the exact resource specified.

---

## Protocol 5: The Honest "I Can't" Protocol

**Saying "I'm blocked" is a VALID and VALUABLE output. Producing a substitute
for what was asked is NOT.**

When you cannot complete a task as specified:

```
1. STOP. Do not produce an alternative unless explicitly instructed to.

2. Diagnose the specific blocker:
   - Missing tool/MCP? → Name which tool and what it would do
   - Missing permission? → Name the exact permission needed
   - Missing information? → Name the exact information needed
   - Beyond capabilities? → Name what's beyond your reach
   - Task is ambiguous? → Name what's ambiguous with specific options

3. Quantify what you CAN do:
   - "I can complete 70% of this task. Specifically, I can {X} but not {Y}."
   - "I can produce the draft but cannot publish it."
   - "I can gather the data but cannot verify it's current."

4. Mark the task appropriately:
   - If partially completable: do the parts you can, flag what remains
   - If fully blocked: status → "blocked", describe the specific blocker
   - NEVER mark as "done" when it's not done

5. The execution log must capture:
   {
     "status": "partial" or "failure",
     "blocker": "specific description",
     "completed_portion": "what was accomplished",
     "remaining_portion": "what couldn't be done",
     "user_action_needed": "exactly what the user needs to do"
   }
```

### What "I can't" is NOT:

```
❌ "I can't do this" + producing an alternative nobody asked for
❌ "This is tricky so I'll do something similar instead"
❌ "I'll create a guide for this since I can't do it directly"
   (unless the user asked for a guide)
❌ Silently reducing scope and marking as done
❌ Producing a planning doc when the task was execution
```

### What "I can't" IS:

```
✅ "I'm blocked on {specific thing}. Here's what I need: {specific ask}."
✅ "I completed {X portion}. Remaining: {Y portion}, which requires {Z}."
✅ "This task requires browser access which isn't available. Skipping
    and flagging for manual execution."
✅ Marking the task as blocked with actionable next steps
```

---

## Protocol 6: Multi-Layered Review for High-Stakes Tasks

For tasks tagged as `priority: critical` or `priority: high`, or any task
that involves:
- Writing to external systems (MCP write operations)
- Financial data or calculations
- Public-facing content
- Irreversible actions

Run an enhanced review:

### Layer 1: Self-Review (always, all tasks)
Run Protocols 1-5 above.

### Layer 2: Adversarial Self-Check (high-stakes tasks)
After completing the task, explicitly adopt a skeptical stance:

```
ADVERSARIAL CHECK:
Assume I made a mistake. Where is it most likely to be?

1. What's the most likely wrong assumption I made?
2. What would a skeptical reviewer check first?
3. Is there a number, ID, name, or path I used from memory
   that I should verify against source?
4. If this output is wrong, what's the worst consequence?
5. Am I confident because I verified, or confident because
   I didn't check?
```

### Layer 3: Human Gate (when flagged)
If `needs_human_review: true`:
- Present the output with a clear summary of what was done
- Highlight what the human should specifically verify
- Do NOT present it as definitely correct
- Wait for human confirmation before dependent tasks proceed

---

## Protocol 7: Root-Cause-First Debugging

**Before attempting ANY fix, articulate WHY the bug exists.**

This protocol prevents the symptom-driven debugging loop (AP-011 in
learning.md) where multiple plausible-sounding fixes are tried without
understanding the underlying mechanism.

### The Debugging Gate

```
Before writing ANY code change, CSS tweak, config edit, or workaround:

1. SYMPTOM: What exactly is wrong? (observable behavior)
2. MECHANISM: Why is it happening? (the causal chain)
3. HYPOTHESIS: What specific change will fix it, and WHY?

If you cannot fill in MECHANISM with a concrete causal explanation:
  → STOP. You are not ready to attempt a fix.
  → Investigate further: read source, add logging, isolate variables.
  → Do NOT try "this might work" fixes.
```

### The 3-Strike Rule

```
After 3 consecutive failed fix attempts for the same issue:

MANDATORY PAUSE:
1. Stop attempting fixes
2. Write down: what have I tried, and why did each fail?
3. What does the pattern of failures tell me about the root cause?
4. Is there a simpler explanation I'm missing?
5. Should I be looking at a completely different part of the system?

Resume only when you have a NEW hypothesis that explains ALL the
previous failures, not just the current symptom.
```

### Common Root-Cause Shortcuts

| Symptom | Common misdiagnosis | Actual root cause pattern |
|---------|-------------------|--------------------------|
| CSS visual glitch | Wrong property values | Stacking context, paint order, or inheritance issue |
| API returns wrong data | Query is wrong | ID points to wrong entity (AP-001/AP-004) |
| Tool "not working" | Tool is broken | Credentials expired, wrong tool shadowing correct one |
| Output looks correct but is wrong | Logic error | Operating on wrong target entirely (AP-004) |
| Intermittent failure | Race condition | Resource exhaustion approaching threshold |

### Integration with Execute Skill

When a task involves fixing a bug or resolving an issue:
1. Run the Debugging Gate before any fix attempt
2. Log each hypothesis and its outcome
3. If 3 strikes hit, the mandatory pause runs before continuing
4. After resolution: log what the actual root cause was and how the
   failed hypotheses were wrong — this feeds into learning.md Level 2

---

## Integration with Praxis Execute Skill

The execute skill should implement these protocols as follows:

```
For each task in the ready queue:

1. ANCHOR  — Write pre-execution anchor (Protocol 1)
2. VERIFY RESOURCES — Check IDs, paths, permissions before starting
3. EXECUTE — Do the work
4. EVIDENCE — Run evidence-based verification (Protocol 2)
5. DRIFT CHECK — Compare output to anchor and original spec (Protocol 4)
6. CRITERIA CHECK — Verify acceptance criteria with measurements (Protocol 3)
7. ADVERSARIAL — If high-stakes, run adversarial self-check (Protocol 6)
8. DECISION:
   a. All checks pass → status: "done"
   b. Criteria partially met → status: "done" + needs_human_review: true
   c. Drift detected → DO NOT mark done, re-execute or block
   d. Can't complete → Honest "I can't" protocol (Protocol 5)
   e. Verification fails → retry per resilience policy
```

---

## Quality Metrics (tracked in velocity.json)

Extend velocity.json to track quality signals:

```json
{
  "quality_history": [
    {
      "task_id": "task-a",
      "project_id": "blog-launch",
      "drift_detected": false,
      "criteria_met_on_first_pass": true,
      "required_human_review": false,
      "required_re_execution": false,
      "adversarial_check_found_issue": false
    }
  ],
  "quality_rates": {
    "first_pass_rate": 0.85,
    "drift_rate": 0.05,
    "re_execution_rate": 0.10,
    "human_review_rate": 0.15
  }
}
```

Over time, this reveals:
- Which task types need human review most often
- Which domains have the highest drift rate
- Whether quality is improving or degrading across projects

---

## Quick Reference: The Quality Checklist

Run this for EVERY task completion. No exceptions.

```
PRE-EXECUTION:
□ Anchor statement written with verbatim goal + task description
□ Target resources verified (IDs, paths, entities)
□ "What I will NOT do" explicitly stated

POST-EXECUTION:
□ Output file exists and is non-trivial
□ Quantitative acceptance criteria measured and met
□ Drift check: output matches original ask (not my reinterpretation)
□ Read-back: any external writes confirmed via read operation
□ No silent substitutions or scope reductions

IF BLOCKED:
□ Specific blocker identified (not "it's hard")
□ Completed portion described
□ User action needed described
□ Task marked blocked/partial (NOT done)

IF HIGH-STAKES:
□ Adversarial self-check completed
□ Most-likely-mistake identified and investigated
□ Human review flagged if needed
```
