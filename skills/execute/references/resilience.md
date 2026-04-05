# Praxis Resilience Reference — v1.0.0

This document is the failure-handling playbook for the Praxis execution engine.
The `/praxis:execute` skill MUST read this reference before beginning any execution
run. Every pattern here was derived from real failure modes encountered in
production Cowork/Claude Code sessions.

---

## How to Use This Document

When executing a task, follow this priority order:

1. **Before execution:** Check for known environment issues (Section 1)
2. **During execution:** If anything goes wrong, find the matching failure
   category and follow its protocol
3. **After execution:** Log any new failure patterns to `resilience.json`
   (Section 11)

The protocols use three severity levels:
- 🟢 **RECOVER** — Fix it and continue. No user involvement needed.
- 🟡 **DEGRADE** — Produce partial value, flag what's missing, continue other tasks.
- 🔴 **HALT** — Stop this task, protect state, notify user. Do not retry blindly.

---

## 1. Environment Failures

### 1a. Path resolution fails

**Detection:** `resolve_praxis_root()` returns empty or a path that doesn't exist.

**Cause:** New Cowork session (different session ID), filesystem mount changed,
user moved the workspace, or running in an unexpected environment.

**Protocol:** 🟢 RECOVER
```
1. Try all resolution strategies in order (see schema.md path resolution)
2. If a .praxis/ directory exists ANYWHERE under /sessions/*/mnt/, use it
3. If found at a new path, update config.json with the new root
4. If not found anywhere:
   a. Check if outputs/ exists somewhere (deliverables survive even if state is lost)
   b. If outputs/ found, reconstruct .praxis/ next to it
   c. If nothing found, inform user: "Praxis state directory not found.
      Run /praxis:init to set up, or tell me where your workspace is."
```

### 1b. Session directory changed (Cowork)

**Detection:** `/sessions/` contains a different session ID than last run.

**Cause:** Cowork was restarted, new session created.

**Protocol:** 🟢 RECOVER
```
1. Scan all session directories for .praxis/
2. The most recently modified .praxis/ is almost certainly the right one
3. Update internal path references for this execution run
4. Log: "Session changed: old={X} new={Y}. State found at {path}."
```

### 1c. Computer was asleep when cron fired

**Detection:** Current time is significantly past the scheduled cron time AND
no execution log exists for the expected run.

**Cause:** Laptop was closed, Cowork was not running.

**Protocol:** 🟢 RECOVER
```
1. Cowork auto-fires missed tasks on wake — this is handled by the platform
2. When the catch-up execution runs, check for ANY ready tasks (not just
   "today's" task) since multiple days may have been missed
3. Execute all ready tasks in dependency order
4. Log: "Catch-up run: {N} days of missed executions recovered."
```

### 1d. Workspace permissions changed

**Detection:** Write operations fail with permission errors.

**Protocol:** 🟡 DEGRADE
```
1. Attempt to write to a temp directory instead
2. Save deliverables to /tmp/praxis-{pid}/ as fallback
3. Inform user: "Can't write to {path} — saved to {fallback}.
   You may need to check folder permissions."
4. Do NOT retry the write to the original path repeatedly
```

---

## 2. MCP / Tool Failures

### 2a. Tool returns an error

**Detection:** MCP tool call returns an error response or exception.

**Protocol:** 🟢 RECOVER → 🟡 DEGRADE
```
1. Check if the error is transient (network timeout, 429 rate limit, 503):
   - Wait 5 seconds, retry once
   - If still failing, wait 30 seconds, retry once more
   - Max 2 retries for transient errors
2. Check if the error is permanent (401 unauthorized, 404 not found, 400 bad request):
   - Do NOT retry. Log the error.
   - If the tool is optional for this task: skip it, note what's missing
   - If the tool is required: mark task as "blocked", explain what's needed
3. Never retry more than twice. Three failures = the tool is down.
```

### 2b. Tool returns empty or null

**Detection:** Tool call succeeds (no error) but response is empty, null,
or contains no useful data.

**Cause:** Query too narrow, data doesn't exist, API returned valid empty set,
or tool is connected but misconfigured.

**Protocol:** 🟢 RECOVER → 🟡 DEGRADE
```
1. If search/query tool: broaden the query, try alternative phrasing
2. If data-fetch tool: verify the ID/path being requested actually exists
   (THIS IS CRITICAL — see 2d below for the "phantom ID" problem)
3. If still empty after reformulation: proceed without this data source,
   note what's missing in the execution log
4. Do NOT fabricate data to fill the gap. Missing data is better than wrong data.
```

### 2c. Tool returns valid-looking but wrong data

**Detection:** Tool returns a response that parses correctly but contains
data that doesn't match expectations — wrong entity, stale data, different
resource than requested.

**Cause:** ID collision, stale cache, wrong scope (querying a different
workspace/project than intended).

**This is the most dangerous failure mode because it's silent.**

**Protocol:** 🔴 HALT (for this specific data point)
```
1. Cross-validate: if the result has a name/title, does it match what
   you expected? If not, DO NOT USE IT.
2. If you're using an ID from a previous session or from memory:
   ALWAYS verify it still resolves to what you think it does.
   (The Workast phantom space_id incident: an ID from a previous
   session was used without verification, causing hours of
   debugging a "code problem" that was actually a "wrong ID" problem.)
3. When in doubt, list/search first, then use the confirmed ID.
4. Log: "Data validation failed: expected {X}, got {Y}. Halting this
   data path."
```

### 2d. The Phantom ID Problem (special case)

**This deserves its own section because it's a recurring trap.**

When you have an ID (space_id, document_id, channel_id, user_id) from:
- A previous session
- Memory/context
- A hardcoded reference in a skill
- A user-provided value

**ALWAYS verify it before using it in a write/mutate operation.**

```
BEFORE: create_task(space_id="abc123", name="My task")  ← DANGEROUS
AFTER:  list_spaces() → find matching space → use that ID  ← SAFE
```

Stale IDs are the #1 cause of "the tool is broken" debugging sessions
that turn out to be "the ID is wrong." Budget 30 seconds for verification
to save potentially hours of false debugging.

### 2e. Tool connected but permissions wrong

**Detection:** Tool call returns a permissions/authorization error, OR
tool can read but not write (or vice versa).

**Cause:** MCP connector authorized with limited scope, org admin hasn't
granted write access, or the tool's OAuth token has expired.

**Protocol:** 🟡 DEGRADE
```
1. Log the exact permission error and which operation failed
2. If read works but write doesn't: complete the task using read data,
   save the write payload locally, inform user what needs manual action
3. If nothing works: skip this tool entirely for this execution
4. Inform user specifically: "{Tool} has {read/write} access but not
   {write/read}. To fix: [specific action in Claude settings / MCP config]."
5. Do NOT repeatedly attempt the forbidden operation
```

---

## 3. Resource Exhaustion

### 3a. Rate limit hit

**Detection:** API returns 429, or tool calls start failing in rapid succession
after a period of working fine.

**Protocol:** 🟢 RECOVER
```
1. Immediately stop spawning new tool calls or subagents
2. Wait 60 seconds (not 5 — rate limits need real backoff)
3. Resume at HALF the previous throughput:
   - If running parallel subagents: cut concurrency in half
   - If making rapid sequential calls: add 2-second delays between calls
4. If hit again: drop to fully sequential, one call at a time
5. Log: "Rate limit hit at {timestamp}. Throttled to {new rate}."
6. NEVER give up on the task because of rate limits. Slow down, don't stop.
```

### 3b. Context window exhaustion

**Detection:** Responses start getting truncated, Claude loses track of
earlier instructions, quality noticeably degrades, or explicit context
length errors appear.

**Cause:** Too much data loaded into context (large files, long execution
history, many tool call results).

**Protocol:** 🟡 DEGRADE
```
1. CHECKPOINT IMMEDIATELY:
   a. Write current progress to disk (execution log, partial deliverables)
   b. Write a handoff summary: what's done, what's in progress, what's next
   c. Save to: .praxis/executions/{pid}/handoff-{timestamp}.json
2. Complete the CURRENT task if possible (don't start new ones)
3. Inform user: "Context is getting heavy. I've checkpointed progress.
   To continue: start a new session and run /praxis:execute — it will
   pick up where I left off."
4. The handoff file IS the continuity mechanism — the next session reads
   it to understand what happened.
```

**Prevention (build into execute skill):**
```
- Subagent results go to DISK, not context. Read only scores/summaries back.
- Don't load entire project history into context. Load only:
  a. Current task details
  b. Immediate dependency outputs (the files this task needs)
  c. The last 3 execution logs (not all of them)
- Every 3 tasks completed in a single session: write a checkpoint
```

### 3c. Quota exhaustion

**Detection:** API returns quota exceeded error, or Cowork shows usage limit.

**Protocol:** 🔴 HALT
```
1. Checkpoint ALL in-progress work immediately
2. Write handoff summary
3. Mark any running tasks as "ready" (not "failed" — they didn't fail,
   they just couldn't run)
4. Inform user: "Usage quota reached. Progress saved. Will resume when
   quota resets or is increased."
5. Do NOT attempt any more tool calls or generations
```

---

## 4. Data Integrity Failures

### 4a. JSON corrupted or invalid

**Detection:** `json.load()` fails on a project file.

**Protocol:** 🟢 RECOVER
```
1. Check if .bak file exists → restore from backup
2. If no backup: check execution logs (they're immutable) and reconstruct
   project state from the log history
3. If reconstruction possible: write new project file, log the recovery
4. If not: inform user with specifics about what was lost
5. This is why the write safety protocol exists — it should prevent this
   from ever happening. If it does happen, there's a bug in the write path.
```

### 4b. Deliverable exists but is truncated/empty

**Detection:** Output file exists (so file-based progress detection marks
task as "done") but file is 0 bytes or suspiciously small.

**Protocol:** 🟡 DEGRADE
```
1. Check file size. If < 100 bytes for a task that should produce
   substantial output: treat as NOT done.
2. Revert task status to "ready"
3. Move the bad file to {filename}.bad.{timestamp}
4. Re-execute the task
5. Log: "Deliverable {file} was truncated ({size} bytes). Re-executing."
```

### 4c. Task marked done but output missing

**Detection:** Task status is "done" but the expected output file doesn't exist
on disk.

**Cause:** File was moved, deleted, or the task was marked done by the
automation status sync without verifying the file.

**Protocol:** 🟢 RECOVER
```
1. Search for the file by name in the project output directory and parent dirs
2. If found elsewhere: update the output path reference
3. If not found: revert task status to "ready", re-execute
4. Log: "Output for {task_id} missing. Status reverted, re-executing."
```

### 4d. Write collision (concurrent access)

**Detection:** The project file has been modified since you last read it
(mtime changed, or content differs from what you expect).

**Cause:** Another scheduled task, a manual /execute, or the /update skill
wrote to the same file while you were working.

**Protocol:** 🔴 HALT (for this write only)
```
1. Do NOT overwrite. Your version may be missing changes from the other writer.
2. Re-read the current file
3. Merge your changes with the current state:
   a. Your task completion → add to the current state
   b. Your execution log → append (logs are additive, not conflicting)
   c. If someone else modified the SAME task: yours wins if you completed it,
      theirs wins otherwise
4. Write the merged result using the safety protocol
5. Log: "Write collision detected. Merged {N} changes."
```

---

## 5. Execution Logic Failures

### 5a. Task is too vague to execute

**Detection:** You read the task description and can't determine a concrete
action to take.

**Protocol:** 🟡 DEGRADE
```
1. Check the goal, milestone context, and prior task outputs for hints
2. If you can make a reasonable interpretation: do it, but note your
   interpretation in the execution log and acceptance criteria check
3. If genuinely ambiguous: mark as "blocked" with a specific question
   for the user. Not "what should I do?" but "This task says 'improve the
   content' — do you mean SEO optimization, readability editing, or
   expanding the word count?"
4. Move on to other ready tasks. Don't let one vague task block the queue.
```

### 5b. Acceptance criteria can't be verified

**Detection:** The acceptance criteria require human judgment ("looks good",
"is professional", "matches brand voice") that Claude can't objectively assess.

**Protocol:** 🟢 RECOVER
```
1. Execute the task fully — produce the deliverable
2. Do your best self-assessment against the criteria
3. Mark the task as "done" but add a flag: "needs_human_review": true
4. In the execution log: "Completed but acceptance criteria require human
   review: {criteria}. Self-assessment: {your honest evaluation}."
5. The /status dashboard should surface tasks flagged for human review
```

### 5c. Task output doesn't match downstream expectations

**Detection:** You complete task A, but when task B (which depends on A) starts,
it can't use A's output because the format, structure, or content doesn't match
what B expects.

**Protocol:** 🟢 RECOVER
```
1. Check if A's output can be adapted/transformed to meet B's needs
   - If yes: do the transformation, log it as an adjustment
   - If no: go back and re-examine A's deliverable specification
2. If A genuinely produced the wrong thing:
   a. Revert A to "ready"
   b. Update A's deliverable spec to clarify what B needs
   c. Re-execute A
   d. Log: "Output format mismatch between {A} and {B}. Re-executing {A}
      with updated spec."
3. If A's output is correct but B's expectations were wrong:
   a. Update B's input expectations
   b. Log the adjustment
```

---

## 6. Session / Agent Hangs

### 6a. Task execution exceeds time budget

**Detection:** You've been working on a single task for more than 2x the
estimated_minutes (or more than 30 minutes for any task, whichever is less).

**Protocol:** 🟡 DEGRADE
```
1. STOP. Checkpoint what you have so far:
   a. Write partial deliverable to disk with a .partial extension
   b. Write execution log noting where you stopped and why
2. Assess: is the task too large? Should it be split?
   a. If splittable: create 2-3 subtasks, mark original as "skipped",
      set new tasks to "ready" with appropriate dependencies
   b. If not splittable: mark as "blocked" with note about complexity
3. Move on to other ready tasks
4. Log: "Task {id} exceeded time budget ({actual}min vs {est}min est).
   Partial output saved. {split/blocked}."
```

**Prevention (build into execute skill):**
```
Before starting any task, calculate the bail-out time:
  bail_time = min(estimated_minutes * 2, 30)
Check progress against bail_time periodically.
```

### 6b. Subagent never returns

**Detection:** You spawned a subagent (background task) and it hasn't produced
output after a reasonable wait period.

**Protocol:** 🟡 DEGRADE
```
1. Do NOT wait indefinitely. Set a mental deadline:
   - Simple subagent task: 5 minutes
   - Complex subagent task: 15 minutes
2. If deadline passes with no response:
   a. Assume the subagent failed silently
   b. Fall back to doing the work inline (in your own context)
   c. Log: "Subagent for {task} timed out. Executed inline."
3. If you can't do it inline (too large for context):
   a. Mark as "blocked" with explanation
   b. Move on
```

### 6c. Tool call hangs (MCP server alive but unresponsive)

**Detection:** Tool call sent, no response, no error — just silence. Other
operations still work (you can read files, think, etc.) but this specific
tool is stuck.

**Protocol:** 🟢 RECOVER
```
1. Do NOT send another call to the same tool immediately (may queue up)
2. Try a different, simpler call to the same MCP server (e.g. a list
   operation instead of a create operation) to test if it's alive
3. If the simple call works: retry the original with simplified parameters
4. If the simple call also hangs: the MCP server is stuck. Skip all
   operations involving this tool for the rest of this execution run.
5. Log: "{MCP server} appears unresponsive. Skipping for this run."
6. Inform user: "{Tool} is not responding. You may need to restart the
   MCP connector in Claude settings."
```

### 6d. Infinite generation / response loop

**Detection:** You notice you're generating repetitive content, or you're
in a loop where each step triggers the same next step.

**This is hard to self-detect, so build in structural guards:**

**Prevention:**
```
1. Maintain a step counter for each execution run. If step_count > 20
   for a single task: something is wrong. Checkpoint and bail.
2. After generating any deliverable, do NOT re-read it to "check" and
   then "improve" it in an unbounded loop. One generation + one review
   pass maximum.
3. If a retry leads to the exact same error: do NOT retry again.
   Two identical failures = stop and escalate.
```

---

## 7. Cascading Failures

### 7a. Upstream task failure blocks multiple downstream tasks

**Detection:** Task A fails → tasks B, C, D (which depend on A) are now stuck.

**Protocol:** 🟡 DEGRADE
```
1. When a task fails, immediately identify ALL tasks that depend on it
   (direct and transitive)
2. Mark all downstream tasks as "blocked" with blocked_by = failed task ID
3. Do NOT attempt to execute blocked tasks — this wastes resources
4. Check: are there ANY ready tasks in the project that DON'T depend on
   the failed task? Execute those instead.
5. Log: "Task {A} failed. Blocking {N} downstream tasks: {list}.
   {M} independent tasks still executable."
6. The /status dashboard should visualize the cascade clearly
```

### 7b. Multiple tasks fail in the same run

**Detection:** More than 2 tasks fail in a single execution run.

**Protocol:** 🔴 HALT
```
1. Stop executing. Multiple failures suggest a systemic issue
   (environment, permissions, resource exhaustion) not individual task problems.
2. Checkpoint all progress
3. Diagnose: what do the failures have in common?
   - Same MCP tool? → Tool is down
   - Same file system path? → Permissions issue
   - All occurred after a certain point? → Context exhaustion
4. Log the pattern diagnosis
5. Inform user: "Multiple failures detected. Likely cause: {diagnosis}.
   Suggested fix: {action}."
```

---

## 8. Stale Context / Amnesia

### 8a. Re-doing completed work

**Detection:** You're about to create a file that already exists, or you're
researching a topic that a previous execution log says was already researched.

**Protocol:** 🟢 RECOVER
```
1. ALWAYS check output directory before starting any task:
   ls $PRAXIS_ROOT/outputs/{pid}/
2. ALWAYS read the last 3 execution logs before starting a run
3. If a deliverable already exists for the current task:
   a. Read it. Is it complete and good? → Mark task done, move on.
   b. Is it partial or bad? → Build on it, don't start from scratch.
4. Never overwrite an existing deliverable without reading it first.
```

### 8b. Contradicting earlier decisions

**Detection:** Hard to self-detect. Build in structural guards.

**Prevention:**
```
1. The execution log is the source of truth for decisions made.
   Before making a significant decision (changing the plan, reinterpreting
   the goal, choosing an approach), check if a prior execution log already
   made this decision.
2. If you find a prior decision: follow it unless there's a specific
   reason not to. Log why you're diverging.
3. The metadata.context field in the project file should contain any
   constraints or decisions that must persist across sessions.
```

---

## 9. Permission / Scope Escalation

### 9a. Attempting an operation beyond Claude's capabilities

**Detection:** You're about to post to a live platform, send an email,
make a payment, or do something irreversible.

**Protocol:** 🔴 HALT
```
1. Check the task type. If it's "manual" or "hybrid" — this is expected.
   Produce the deliverable (draft the post, compose the email, prepare
   the content) and flag for user action.
2. If it's marked "autonomous" but requires a live/irreversible action:
   a. Reclassify the task as "hybrid"
   b. Complete the preparation work
   c. Log: "Task {id} reclassified from autonomous to hybrid.
      Requires user action: {specific action needed}."
   d. Mark with "needs_human_review": true
3. NEVER attempt an irreversible external action without explicit
   user confirmation, regardless of task classification.
```

### 9b. Discovering missing permissions mid-execution

**Detection:** You start a task, make progress, then hit a permission wall
partway through.

**Protocol:** 🟡 DEGRADE
```
1. Save everything you've produced so far
2. Note exactly what permission is missing and where you hit the wall
3. Complete whatever parts of the task DON'T require the missing permission
4. Mark the task with a split status:
   "status": "blocked",
   "notes": "Completed {X}. Blocked on {Y} — needs {permission}."
5. Do NOT mark as "failed" — partial progress has value
```

---

## 10. Interleaving Conflicts

### 10a. Concurrent execution detected

**Detection:** Two Praxis executions are running simultaneously (manual
/execute while cron is running, or two cron catches-up overlapping).

**Prevention (build into execute skill):**
```
1. At the START of every execution run, create a lock file:
   echo $$ > $PRAXIS_ROOT/.praxis/.lock
2. Before creating the lock, check if one exists:
   if [ -f "$PRAXIS_ROOT/.praxis/.lock" ]; then
     LOCK_AGE=$(( $(date +%s) - $(stat -c %Y .lock 2>/dev/null || echo 0) ))
     if [ $LOCK_AGE -lt 1800 ]; then  # 30 minutes
       echo "Another execution is in progress. Skipping."
       exit 0
     else
       echo "Stale lock detected (${LOCK_AGE}s old). Removing."
       rm -f "$PRAXIS_ROOT/.praxis/.lock"
     fi
   fi
3. At the END of every execution run: rm -f $PRAXIS_ROOT/.praxis/.lock
4. If the execution crashes, the lock becomes stale. The 30-minute timeout
   prevents permanent lockout.
```

---

## 11. Infrastructure / Deployment Failures

### 11a. Shared credential revocation (Credential Cascade)

**Detection:** Multiple unrelated MCP tools simultaneously return auth errors
(`invalid_grant`, `Permission denied`, `token revoked`) — especially after a
new tool was recently added or an existing tool's OAuth config was changed.

**Cause:** Tools sharing a GCP project or OAuth client. Modifying the consent
screen, adding scopes, or registering a new client can revoke all existing
refresh tokens for every tool on that project.

**Protocol:** 🔴 HALT
```
1. Do NOT retry auth for any affected tools — all tokens are invalid.
2. Identify the common infrastructure:
   - Which GCP project do the affected tools share?
   - What changed recently? (New tool added? Scope modified?)
3. Checkpoint all in-progress work.
4. Inform user with specific diagnosis:
   "Multiple tools lost authentication simultaneously. Likely cause:
    shared GCP project [project-id] had credentials revoked.
    Fix: re-authorize each affected connector in Claude settings."
5. Log to resilience.json with category "credential_cascade".
```

**Prevention:**
```
- During capability inventory: note which tools share OAuth infrastructure
- Flag shared-credential tools as "blast radius" risks in the execution log
- Recommend dedicated GCP projects per MCP server for production deployments
```

### 11b. I/O channel conflict (stdout/stdin hijack)

**Detection:** MCP server crashes with JSON parse errors immediately after
a tool call, or hangs indefinitely waiting for input.

**Cause:** Libraries using `console.log()` (pollutes stdout, which MCP uses
for JSON-RPC) or interactive prompts like `input()` / `client.start()`
(blocks stdin, which MCP uses for receiving messages).

**Protocol:** 🟡 DEGRADE
```
1. If MCP server crashes: skip all tools on that server for this run.
2. Check if an alternative tool/MCP can accomplish the same task.
3. Log: "{MCP server} crashed — likely stdout/stdin conflict.
   Requires code fix in the MCP server, not a runtime workaround."
4. This is NOT retryable — the server will crash every time.
```

### 11c. Manifest-handler desync

**Detection:** Tool call returns "not implemented" or generic error despite
the tool appearing in the available tools list.

**Cause:** MCP server's plugin.json or tool registry lists tools that have
no corresponding handler implementation. The tool is advertised but doesn't
actually exist.

**Protocol:** 🟡 DEGRADE
```
1. Log the non-functional tool name and server.
2. Remove from capability inventory for this execution run.
3. Check if an alternative tool can accomplish the task.
4. Inform user: "{tool_name} is listed but not implemented in
   {server_name}. This is a server bug, not a config issue."
```

### 11d. Tool shadowing

**Detection:** Tool calls succeed but return data from the wrong source
(wrong account, wrong workspace, unexpected format).

**Cause:** Multiple MCP connectors serve the same function (e.g. built-in
Google Drive connector AND a custom Drive Tools MCP). The platform routes
requests to the wrong one.

**Protocol:** 🟢 RECOVER
```
1. When multiple tools serve the same function, explicitly use the
   full tool name (e.g. mcp__Custom_Drive_Tools__gdrive_list vs
   mcp__google_drive__search).
2. Verify which tool actually handled the request by checking the
   response format/content against expectations.
3. Log which tool was used and whether it was the intended one.
4. If the wrong tool is being used: explicitly call the correct one
   by its full MCP server prefix.
```

---

## 12. Platform Resource Management

### 12a. Disk space exhaustion

**Detection:** Bash commands fail with "No space left on device". File writes
produce 0-byte files. Package installs fail.

**Cause:** Cowork VM disk (~10GB) filled by accumulated sessions, package
caches, browser installs, and temp files that are never cleaned up.

**Protocol:** 🟡 DEGRADE → 🟢 RECOVER
```
1. Check disk: df -h / | awk '{print $5}'
2. If >90% full:
   a. Clear pip cache: pip cache purge
   b. Clear npm cache: npm cache clean --force
   c. Remove temp files: rm -rf /tmp/praxis-* /tmp/*.tmp
   d. Check for large files: du -sh /sessions/*/mnt/ | sort -h | tail -5
3. If still >95%: use /tmp for outputs (volatile but functional)
4. Log: "Disk at {X}%. Cleaned {Y}MB. Continuing with reduced capacity."
```

**Prevention (build into execute skill pre-flight):**
```
Before every execution run:
  DISK_PCT=$(df -h / | awk 'NR==2{print $5}' | tr -d '%')
  if [ "$DISK_PCT" -gt 80 ]; then
    echo "WARNING: Disk at ${DISK_PCT}%"
    # Run cleanup
  fi
  if [ "$DISK_PCT" -gt 95 ]; then
    echo "CRITICAL: Disk at ${DISK_PCT}%. Halting until space is freed."
    exit 1
  fi
```

### 12b. Silent tool disabling

**Detection:** A tool that previously worked now returns errors or is missing
from the tool list, with no explicit notification.

**Cause:** Connector was disabled in Claude Desktop settings (manually or
by update). MCP server was uninstalled. Extension was disabled.

**Protocol:** 🟡 DEGRADE
```
1. During pre-flight: compare current tool list against task requirements
2. If a required tool is missing that was previously available:
   a. Check if an alternative exists (search_mcp_registry)
   b. If no alternative: mark dependent tasks as blocked
   c. Inform user: "{tool} is no longer available. It may have been
      disabled. Check Claude settings → Connected tools."
3. Log the disappearance to resilience.json for pattern tracking
```

---

## 13. The Learning Loop: resilience.json

Every time Praxis encounters and recovers from a failure, log it.
Over time, this becomes a project-specific knowledge base of what goes wrong
and how to handle it.

```json
{
  "version": "1.0.0",
  "updated_at": "ISO-8601",
  "patterns": [
    {
      "id": "res-001",
      "category": "mcp_tool_failure",
      "subcategory": "phantom_id",
      "description": "Workast space_id from previous session was invalid",
      "detection": "create_task returned 'space not found' error",
      "resolution": "Always list_spaces() before using a space_id",
      "prevention": "Never reuse IDs from memory — verify first",
      "occurrences": 1,
      "first_seen": "ISO-8601",
      "last_seen": "ISO-8601",
      "project_ids": ["ga4-audit"]
    }
  ],
  "statistics": {
    "total_failures": 0,
    "total_recoveries": 0,
    "recovery_rate": 0.0,
    "most_common_category": null,
    "mean_time_to_recover_minutes": null
  }
}
```

**The execute skill should:**
1. Read `resilience.json` at the start of every run
2. Check if any known patterns apply to the current task's resources
3. Apply preventive measures (e.g. verify IDs before use if phantom_id pattern exists)
4. After any failure+recovery: append to the patterns array
5. Update statistics

This is how Praxis gets smarter over time — not just velocity estimation,
but failure prediction and prevention.

---

## 14. The Watchdog Pattern (for freeze detection)

Since a frozen agent can't detect its own freeze, the watchdog must be
external. This requires a SECOND scheduled task:

```
taskName: "praxis-watchdog"
cron: "30 9 * * *"   ← 30 minutes after the main execution cron

description: |
  Praxis watchdog. Check if the main execution run completed.

  1. Read all .praxis/projects/*.json
  2. For each active project: check if today has an execution log
  3. If the main cron was supposed to run at 9:00 and it's now 9:30:
     a. No execution log for today → the run didn't happen or is hung
     b. Lock file still exists → execution is stuck
  4. If stuck:
     a. Remove stale lock file
     b. Write a watchdog alert to .praxis/alerts/watchdog-{date}.json
     c. Attempt to run the execution engine for any ready tasks
  5. If all clear: no action needed
```

This is optional but recommended for any project with autonomous tasks.
The watchdog is a safety net, not a primary mechanism.

---

## Quick Reference: Decision Tree

```
Something went wrong. What kind of error?

├─ Can I still write to disk?
│  ├─ YES → Checkpoint first, then handle
│  └─ NO → Disk full? Clean caches (§12a). Else /tmp fallback. Alert user.
│
├─ Is the error from a tool/MCP?
│  ├─ Error response → Check if transient (retry) or permanent (skip)
│  ├─ Empty response → Broaden query, verify IDs, or skip
│  ├─ No response (hang) → Test with simple call, then skip
│  ├─ Wrong data → HALT this data path. Verify IDs. Never trust stale refs.
│  ├─ "Not implemented" → Manifest-handler desync (§11c). Skip tool.
│  └─ Tool missing entirely → Silent disable (§12b). Check alternatives.
│
├─ Is it an auth/credentials issue?
│  ├─ Single tool auth failure → Retry once, then mark tool unavailable
│  ├─ Multiple tools auth failure → Credential cascade (§11a). HALT.
│  └─ Read works, write doesn't → Permission mismatch. Degrade to read-only.
│
├─ Is it a resource issue?
│  ├─ Rate limit → Slow down (don't stop). 60s backoff minimum.
│  ├─ Disk >90% → Run cleanup (§12a). Continue if space recovered.
│  ├─ Context heavy → Checkpoint. Complete current task. Suggest new session.
│  └─ Quota → Full stop. Checkpoint everything.
│
├─ Is it a data issue?
│  ├─ Corrupt JSON → Restore from .bak
│  ├─ Missing file → Search, then re-execute
│  ├─ Truncated file → Rename .bad, re-execute
│  ├─ Stale file → Re-read from disk. Check mtime. (AP-012)
│  └─ Write collision → Re-read, merge, write
│
├─ Is it a logic issue?
│  ├─ Task too vague → Interpret or block with specific question
│  ├─ Can't verify criteria → Complete task, flag for human review
│  ├─ Output format mismatch → Adapt or re-execute upstream task
│  └─ Debugging loop (3+ failed fixes) → STOP. Root-cause analysis (quality.md §7)
│
├─ Is it a hang/freeze?
│  ├─ Task over time budget → Checkpoint partial work, split or block
│  ├─ Subagent timeout → Fall back to inline execution
│  ├─ MCP server crash → Likely I/O conflict (§11b). Skip server.
│  └─ Suspected loop → Check step counter, bail at 20
│
└─ Multiple things failing?
   ├─ >2 failures in one run → HALT. Diagnose systemic cause. Alert user.
   ├─ All auth failures → Credential cascade (§11a)
   └─ All I/O failures → Disk full (§12a) or environment broken
```
