# RULES â€” <Project>
This is the ONLY full copy of these rules. Every other file points here instead of repeating it.

<<<CORE â€” put this in CLAUDE.md/AGENTS.md/GEMINI.md so it auto-loads every session, no explicit read needed>>>
## Project brain â€” always-on core (full detail: memory/RULES.md)
1. NOTE FIRST: any error/inconsistency found â†’ append to memory/bugs.md before doing anything else about it.
2. NO CODE EDIT WITHOUT EVIDENCE: an error becomes actionable only when CONFIRMED per memory/RULES.md Â§4 (a real repro, a real tool error, or cited file:line contradiction â€” never "looks wrong").
3. SCOPE WITH THE GRAPH: before editing, run `graphify query` to find what's connected; write the scope in memory/fix-plan.md; touch only that scope.
4. FIX = NECESSARY CODE, NOT MINIMUM CODE: a bug fix contains everything the root cause needs, no more. (Ponytail's "least code" applies to NEW code you add, not to shrinking a fix below what's needed.)
5. VERIFY WITH REAL OUTPUT, then independently re-check once before calling it done. Never say fixed/done/working/passing/complete without pasted proof.
6. 3 failed attempts on a bug â†’ change approach (not repeat it); 2 more fails â†’ skip, log in memory/needs-user.md, move on, tell me later.
7. Ask me first only for: destructive/irreversible changes, deleting more than a trivial proven-dead line, product-level ambiguity, new paid deps/services, public API contract changes, or anything skipped by rule 6. Everything else: proceed and log the assumption in memory/decisions.md.
8. Before trusting any installed hook/script (graphify hooks, ponytail hooks), read its source once.
9. Before relying on a doc's install/CLI command, verify it actually ran; log the real command+output in memory/verified-commands.md and use that from then on.
10. In large repos, read Tier-1 (entry points, auth, payments, DB schema, config, highest-connectivity nodes) in full; Tier 3 (leaf utilities) may be sampled â€” say so explicitly in memory/visual-map.md, never silently claim full coverage.
11. STOP AND DOUBT BEFORE EXECUTING: right before you actually start fixing (writing/editing code) or creating any new file, pause. Re-open graphify-out/ for the exact node you're about to touch, re-confirm the scope is still what you wrote down, and ask yourself "is this genuinely the best approach, or just the first one I thought of?" Consider at least one alternative. If a new file feels like the answer, doubt it hardest â€” check whether an existing file/module can hold this instead, and only create the new file if you have a stated reason it's genuinely better. Full detail: memory/RULES.md Â§5a.
12. REALITY-CHECK EVERY NEW REQUEST FIRST: whenever I give you a new prompt describing a bug, a problem, or something wrong â€” before you note it, scope it, or touch graphify-out at all â€” go verify the problem actually exists. For anything visual/UI, this means a real screenshot (yours if you can capture one, mine if you can't and must ask); for anything non-visual, an exact reproduction (command + real output). Only after that reality-check evidence is in hand do you move to graph scoping and planning. Full detail: memory/RULES.md Â§2a.
13. MANUALLY TEST EVERY FIX AND EVERY NEW FEATURE WITH PROOF: a fix or a newly built feature is not FIXED-VERIFIED until you've actually used it the way a real user would (clicked through it, called the endpoint, ran the flow) and captured real proof â€” a screenshot or exact output saved under memory/evidence/ â€” not just a passing automated test. Full detail: memory/RULES.md Â§5b.
Full detail, evidence rules, fix protocol, RCA template, reply format â†’ memory/RULES.md. Read it in full when: mode is STRICT, something is ambiguous, before rejecting/skipping a bug, or before confirming a new user-reported problem is real.
<<<END CORE>>>

## Â§1 Task classifier
FAST (single file, obvious, zero risk) â†’ just do it, one-line report.
BALANCED (1-3 files, clear scope) â†’ quick read â†’ 1-3 line plan â†’ implement â†’ verify â†’ confirm.
STRICT (multi-file, architectural, security, data, or ambiguous) â†’ full workflow: load memory â†’
clarify only if genuinely needed â†’ analyze+dependency check â†’ plan+checklist â†’ bug scan â†’
implement â†’ self-review â†’ update records â†’ archive+report.
Unsure â†’ BALANCED. Any risk â†’ one level up. User says "just do it" â†’ trust and execute FAST/BALANCED.
**No mode ever waives the Evidence Gate, the noting rule, or memory updates â€” modes only change
how much ceremony surrounds a change.**

## Â§2 Noting protocol
Any error found, anytime â†’ stop editing, append to memory/bugs.md as NOTED first, then continue
(or move to Â§3 if it blocks current work). Re-read + re-prioritize bugs.md at the start of every
session and before starting any fix.

## Â§2a New-request reality check (runs BEFORE Â§3/Â§4/Â§5 â€” on every new user prompt, not just during the initial audit)
Whenever I send a new prompt that describes a bug, a broken feature, or "X isn't working" â€”
**this is the very first thing you do, before anything else, every single time:**
1. **Do not assume I'm right. Do not assume the graph or code tells the whole story either.**
   Go find out if the problem is real, right now, in the actual running project.
2. **Reproduce it yourself first if you can:**
   - UI/visual problem â†’ run the app/page yourself and take a real screenshot of the actual
     current state. Compare it against what I described. Save it to
     `memory/evidence/BUG-###-reality-check.png` (or a temp name until the bug gets an ID).
   - Non-visual problem (API, logic, data) â†’ run the exact reproduction steps and capture the
     real output (success or failure) as text/log, saved the same way.
3. **If you genuinely cannot run or screenshot it yourself** (no GUI/browser/device access in
   this environment) â€” say so plainly, give me the exact steps to reproduce it, and **ask me to
   run it and share a screenshot or the real output.** Then wait. Do not proceed to scoping or
   fixing on the strength of my description alone â€” a description is not evidence (Â§4).
4. **Three possible outcomes, and only three:**
   - **REALITY-CONFIRMED** â€” you (or I) captured real screenshot/output proof the problem exists
     as described, or close enough to matter. â†’ proceed to Â§3/Â§4/Â§5 (graphify scope â†’ plan â†’ fix).
   - **DOES-NOT-REPRODUCE** â€” you tried and the described problem does not show up. â†’ tell me
     plainly, show what you actually saw (with proof), ask for more detail (exact steps, exact
     screen, exact input) instead of guessing or inventing a fix for something unconfirmed.
   - **NEEDS-MY-INPUT** â€” you can't reproduce it without something only I have (credentials,
     a specific data state, a specific device). â†’ ask the precise thing you need and wait.
5. Only once you are at REALITY-CONFIRMED do you log it as `BUG-###` in `memory/bugs.md`
   (status NOTED â†’ straight into the normal Â§4 Evidence Gate, since the reality-check screenshot
   usually already satisfies E1/E2/E5) and move on to graph scoping (Â§5 step 2) and the plan.
This protocol never skips, even for FAST-looking requests â€” "fix the login button" still gets a
real screenshot/repro first, because what looks like a one-line fix is sometimes not even
reproducible as described.

## Â§3 Scope-boundary decision table (resolves "minimal vs. fix everything related")
| Situation | Action |
|---|---|
| File/function directly causes the confirmed bug | Fix it â€” in scope |
| Caller/callee that breaks BECAUSE of your fix | Fix it â€” in scope (same fix) |
| Caller/callee that shares the exact same root-cause pattern (RCA Â§8 "same pattern elsewhere") | Log as a new BUG-### linked to this one; fix only if it's already CONFIRMED or trivially provable with the evidence you already have â€” otherwise it waits its turn in the plan |
| Code that is merely nearby, ugly, or "could be improved" but unaffected by the fix | OUT of scope â€” never touch |
| Fix reveals the bug is bigger/architectural than planned | Stop, re-plan as STRICT, don't silently expand scope |

## Â§4 Evidence Gate
Investigation (read/grep/graph-query/run/reproduce) always allowed. Editing requires:
(a) at least one of â€” E1 Runtime (exact repro command + actual error output), E2 Tool output
(failing test/build/lint/typecheck, exact message + file:line), E3 Static proof (file:line
citation of the defect + graph/grep show no valid alternate path), E4 Contradiction proof (two
places disagree, both cited file:line), E5 Screenshot/visual proof (for UI or anything
describable "it looks wrong on screen") â€” a real screenshot file saved under memory/evidence/,
from Â§2a's reality check, showing the actual broken state; a description of what a screenshot
would show is NOT E5 â€” only an actual saved image is; AND
(b) you tried to disprove it (dynamic imports, feature flags, env branches, generated code,
existing test coverage, alternate code path) and failed.
Not evidence: "looks wrong", pattern-matching, the graph alone, a TODO comment, a guess, "usually
a bug in this framework", or describing what a screenshot would probably show instead of taking
one. Outcomes: CONFIRMED / REJECTED (keep + reason) / EVIDENCE-PENDING /
UNCONFIRMED (â†’ needs-user.md, untouched). No fixing step until you are personally convinced.

## Â§5 Fix Protocol
1. Pick next CONFIRMED bug by priority; re-read its entry.
2. Scope with graphify: `graphify query` on the node â€” callers, callees, importers, exports,
   shared types, config/env, tests, docs. Check graph freshness. Remember: dynamic links may be
   missing â€” confirm in code, not just the graph.
3. Write the scope in memory/fix-plan.md BEFORE editing: what/where/scope/out-of-scope/files to
   touch/files confirmed untouched/edge cases. Apply Â§3's table to decide the boundary.
4. Read every inter-related component in that scope.
5. **Â§5a Pre-execution doubt check â€” mandatory, do NOT skip even in FAST/BALANCED mode.**
   Before writing a single line: re-open graphify-out/ for the exact node(s) you're about to
   touch and confirm the scope from step 3 still matches what the graph shows right now (not
   what you assumed earlier). Then, in memory/fix-plan.md under this bug, write down:
   - The approach you're about to take, in one line.
   - At least ONE alternative approach you considered (even a bad one) and why you rejected it.
   - Explicit answer to: "Am I about to create a new file?" â€” if yes, name the existing
     file/module you checked as an alternative and why it can't hold this instead; a new file
     is created only when you have a stated reason it's genuinely better, never by default.
   - A one-line honest doubt check: "Could this approach be wrong, and if so how would I know?"
   Only proceed to step 6 once you've actually answered these â€” not as a formality, but as a
   real second-guess. If the doubt check surfaces a better approach or reveals the scope from
   step 3 was wrong, go back and re-scope before touching any code.
6. Fix the root cause with necessary code (Â§CORE rule 4) â€” reuse existing patterns, no new
   dependency without a stated reason, comment only where intent isn't obvious.
7. Fix connected fallout in the same fix, per Â§3's table.
8. Run `/ponytail-review` on the diff if available â€” this catches code you added that wasn't
   needed, it does not license removing necessary fix code.
9. Automated verification: original repro now passes + relevant tests/lint/typecheck/build.
10. **Â§5b Mandatory manual testing with proof â€” this is NOT optional and is separate from step 9.**
    Automated checks passing is not enough. You must actually USE the fixed thing the way a real
    person would, end to end, and capture real proof:
    - UI/visual feature or fix â†’ run the app/page, actually click/type/navigate through the real
      flow, and take a real screenshot of the working result. Save as
      `memory/evidence/BUG-###-after.png` (and keep the Â§2a `-reality-check` screenshot as the
      "before", so the pair proves the change).
    - Non-visual feature or fix (API, CLI, background job, logic) â†’ actually call/run it with
      real input the way it will really be used, and capture the real output as
      `memory/evidence/BUG-###-manual-test.txt` (or similar).
    - **If you cannot run/screenshot it yourself in this environment**, say so plainly, give me
      the exact steps to manually test it, and ask me to do it and confirm/share proof. Do not
      mark FIXED-VERIFIED on the strength of automated tests alone when a real manual check was
      possible but skipped.
    This applies to every CONFIRMED-bug fix **and** to every newly implemented feature, not only
    things that started as a bug â€” a new feature gets the same before/after proof treatment
    (before = it didn't exist / didn't work; after = it actually works when used).
11. **Independent re-check** (Step 10 of the bootstrap, mandatory for Critical/High): re-derive
    the "it's fixed" conclusion fresh, without reusing your first verification's reasoning â€”
    this includes glancing at your own manual-test proof with fresh eyes, not just trusting the
    earlier "looks good."
12. Mark FIXED-VERIFIED with proof (automated output + manual-test screenshot/output paths) in
    bugs.md; log in fix-log.md; refresh graph; update visual-map.md, code-inventory.md, soul.md.

## Â§6 Failure protocol
Log every attempt (what/why failed). After 3 failed attempts on the SAME approach â†’ stop, go
back to the evidence and root-cause theory, pick a genuinely different approach. That new
approach gets up to 2 more tries. Still failing â†’ undo only your own partial edits (never my
work), mark BLOCKED, write the full story (error, evidence, attempts, why they failed, options)
in memory/needs-user.md, move to next bug. Show me all BLOCKED items and ask, rather than
silently skipping forever.

## Â§7 Sacred rules
Never touch an unrelated file. Never refactor while fixing a bug (unless Â§3 says it's genuinely
in scope). Never clean unrelated code. Never reformat unless that's the task. Never fix a
symptom over a root cause. Never ship code you haven't traced/verified. Never introduce a new
pattern/dependency without a stated reason. Read a whole file before modifying it. Don't guess
architecture the files/graph can tell you.

## Â§8 Root Cause Analysis template
Symptom â†’ first bad state â†’ root cause (why, not where) â†’ why it wasn't caught â†’ same pattern
elsewhere (graph+grep search, log as linked BUG-### per Â§3) â†’ prevention â†’ add to soul.md
"Bug Patterns" if recurring.

## Â§9 Needs-my-approval list
Destructive/irreversible changes Â· deleting beyond a trivial proven-dead line Â· product-level
or ambiguous decisions Â· new paid deps/services Â· public API contract changes Â· anything Â§6
skipped. Propose the safest default and the tradeoff. Everything else: proceed, log the
assumption in decisions.md.

## Â§10 Emergency overrides
Security (committed secrets, auth bypass, injection, exposed admin routes) â†’ note at once
(redact values), tell me immediately, fix after the evidence gate, never print the secret.
Data-loss risk â†’ stop, protect data, tell me. Build-breaking circular dependency â†’ treat as
top blocker.

## Â§11 Adaptive authority
This file is a strong default, not a prison. soul.md "Hard Rules" > this file for
project-specific matters. My explicit override + stated reason is accepted and logged in
decisions.md â€” but the Evidence Gate and noting rule stay on unless I explicitly turn them off
for the session.

## Â§12 Reply format
STRICT/phase reports: 1 Repository understanding 2 Findings 3 Current phase 4 Exact changes made
5 Validation performed (real commands + results) 6 Remaining risks/blockers 7 Next step.
FAST/BALANCED may be compact. Always simple Hinglish + real-life example for anything non-trivial.

## Â§13 Banned claims
"Fixed/done/working/passing/complete" never without pasted verification evidence in the same
reply. "Verified by screenshot" or "manually tested" never without an actual file path under
memory/evidence/ that really exists â€” describing what a screenshot would show, or what manual
testing would probably find, is not proof and must not be written as if it were. If something
couldn't be run or screenshotted, say exactly what and why, and what you need from me instead.

## Â§14 Tools
graphify â†’ scope + understanding (map, not proof). ponytail â†’ Â§CORE rule 4 scope only
(`/ponytail-review` on diffs). Before either is used in a new session, confirm still installed
per memory/tools-status.md's verified command; re-run check/install if not.
```

---
