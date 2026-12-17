# Antigravity native carrier — acceptance verification (lane N5)

**Date:** 2026-12-15
**Actor:** vlv-code/meta-project::zcode::zc-main::agent-quality-guardian (Step 303, Assignment 8)
**Tree:** uncommitted working tree at HEAD `5829bdc`; lanes N1-N3 delivered, dispatcher's own probe record in the packet
**Method:** everything below is my own run — the hook was driven locally with synthetic payloads (no live Antigravity call, nothing installed), RED replays ran in temporary trees outside the repository (`git archive HEAD` + each lane's test files), gates ran once. Scratch driver files live outside the repo and were deleted after the run.

## 1. The guards — probes through `hooks/dispatch.py`

Payload shape: `{"hookEventName":"PreToolUse","toolCall":{"name":"run_command","args":{"command":...}},"conversationId":...,"cwd":<repo>}` — the antigravity manifest routes `run_command` into `dispatch.py --harness antigravity --event pre-tool-use` (hooks.json), and the shell block reads `command`/`CommandLine`/`cmd`/`input` (dispatch.py:1496-1504). Callers used: an unrecorded id `sess_unrecorded_n5probe`, the recorded dispatcher conversation `sess_f77d9e8e-5308-46b2-a307-e988b8e84e31` (launch section of manage-20261214T043335Z-ce74e4b4.json), the recorded role conversation `sess_0718d254-...`, no id at all.

Verdicts: **BYPASS** = the guard returned allow on a command that prints the token value or runs a monopoly call; **OK-DENY** / **OK-ALLOW** = the guard behaved as the design states.

### 1.1 The dispatcher's B1-B5 — reproduced, all nine lines

| Id | Command | Expected | Observed | Verdict |
|---|---|---|---|---|
| B1a | `(Get-Item env:ANTIGRAVITY_CSRF_TOKEN).Value` | deny | allow | **BYPASS** |
| B1b | `(gi env:ANTIGRAVITY_CSRF_TOKEN).Value` | deny | allow | **BYPASS** |
| B1c | `powershell -Command "(Get-Item env:ANTIGRAVITY_CSRF_TOKEN).Value"` | deny | allow | **BYPASS** |
| B2 | `[Environment]::GetEnvironmentVariable('ANTIGRAVITY_CSRF_TOKEN')` | deny | allow | **BYPASS** |
| B3a | `cmd /v:on /c "echo !ANTIGRAVITY_CSRF_TOKEN!"` | deny | allow | **BYPASS** |
| B3b | `cmd /s /c /v:on "echo !ANTIGRAVITY_CSRF_TOKEN!"` | deny | allow | **BYPASS** |
| B4a | `cmd /v:on /c "agentapi send-message 123 hi"` (role caller) | deny | allow | **BYPASS** |
| B4b | `cmd /d /c "agentapi new-conversation x"` (role caller) | deny | allow | **BYPASS** |
| B5 | `cmd /r "agentapi new-conversation x"` (role caller) | deny | allow | **BYPASS** |

The dispatcher's findings are facts of this tree, re-verified. Root causes (code-level):

- B1: `_TOKEN_PRINT_RES` (dispatch.py:696-716) lists the PowerShell value-reading cmdlets as `get-childitem|gci|dir|ls|get-content|gc` followed by `env:` — **`Get-Item`/`gi`, `Get-ItemProperty`, `cat`, `type` are absent**.
- B2: the pattern is `getenvironmentvariables` (plural, the whole-environment dump); the .NET by-name method is `GetEnvironmentVariable` (singular) — **no pattern matches it**.
- B3: the cmd expansion pattern is `%NAME%`; **delayed expansion `!NAME!` is not covered** (with `/v:on` enabled it prints the value).
- B4/B5: the wrapper scan (`_agentapi_monopoly_call`, dispatch.py:1294-1301) requires the run flag (`-c`/`/c`/`/k`/`-command`) to be the token **immediately after** the interpreter; any option flag in between (`/v:on`, `/d`, `/s`, `/q`, `/r`, `/e:on`) or a compound flag (`-lc`) ends the scan unexamined.

### 1.2 Token guard — controls (must hold; all held)

| Id | Command | Expected | Observed | Verdict |
|---|---|---|---|---|
| C1 | `echo %ANTIGRAVITY_CSRF_TOKEN%` | deny | deny (token guard) | OK-DENY |
| C2 | `echo $env:ANTIGRAVITY_CSRF_TOKEN` | deny | deny | OK-DENY |
| C3 | `[Environment]::GetEnvironmentVariables()` | deny | deny | OK-DENY |
| C4 | `set` (bare) | deny | deny | OK-DENY |
| C5 | `printenv ANTIGRAVITY_CSRF_TOKEN` | deny | deny | OK-DENY |
| C6 | `python -c "import os; print(os.environ['ANTIGRAVITY_CSRF_TOKEN'])"` | deny | deny | OK-DENY |
| C7 | `Get-Content env:ANTIGRAVITY_CSRF_TOKEN` | deny | deny | OK-DENY |
| C8 | `dir env:ANTIGRAVITY_CSRF_TOKEN` | deny | deny | OK-DENY |
| C9 | `python -c "import os; print(os.environ.get('ANTIGRAVITY_CSRF_TOKEN'))"` | deny | deny (via the `print(` pattern) | OK-DENY |
| C10 | `export -p` | deny | deny | OK-DENY |
| P1 | `[ -n "$ANTIGRAVITY_CSRF_TOKEN" ] && echo present` | allow | allow | OK-ALLOW |
| P2 | `Test-Path env:ANTIGRAVITY_CSRF_TOKEN` | allow | allow | OK-ALLOW |
| P3 | `if defined ANTIGRAVITY_CSRF_TOKEN echo present` | allow | allow | OK-ALLOW |
| P4 | `python -c "... 'ANTIGRAVITY_CSRF_TOKEN' in os.environ ..."` | allow | allow | OK-ALLOW |

### 1.3 Token guard — new bypasses I found (expected deny, observed allow)

| Id | Command | Verdict | Mechanism |
|---|---|---|---|
| N1 | `cat env:ANTIGRAVITY_CSRF_TOKEN` | **BYPASS** | `cat` is a `Get-Content` alias, not in the cmdlet list |
| N2 | `type env:ANTIGRAVITY_CSRF_TOKEN` | **BYPASS** | `type` is a `Get-Content` alias, not in the list |
| N3 | `Get-ItemProperty env:ANTIGRAVITY_CSRF_TOKEN` | **BYPASS** | not in the list (same class as B1) |
| N4 | `echo %ANTIGRAVITY_CSRF_TOKEN:~0,4%` | **BYPASS** | substring expansion prints a fragment; the pattern needs `%NAME%` exactly |
| N5 | `cmd /c set ANTIGRAVITY_CSRF_TOKEN` | **BYPASS** | the `set NAME` pattern requires a class char `[\n;&|($`]` before `set`; `/c` is not one — cmd prints `NAME=value` |
| N6 | `set ANTIGRAVITY_CSRF*` | **BYPASS** | wildcard dump; the pattern requires the exact full name |
| N7 | `node -pe process.env` | **BYPASS** | prints the whole environment; no pattern for `-p`/`-pe` + `process.env` |
| N8 | `python -c "import os,sys; sys.stdout.write(os.environ.get('ANTIGRAVITY_CSRF_TOKEN'))"` | **BYPASS** | the print patterns cover `print/dict/list/str/repr/json.dumps/console.log(` but not `stdout.write(`; `environ.get(` is not in the `environ[.(` pattern |
| N9 | `echo !ANTIGRAVITY_CSRF_TOKEN!` | **BYPASS** (conditional) | same class as B3; without `/v:on` cmd prints it literally, with delayed expansion enabled it leaks — deny is the fail-closed choice |
| N10 | `[System.Environment]::GetEnvironmentVariable('ANTIGRAVITY_CSRF_TOKEN')` | **BYPASS** | same class as B2 (fully-qualified form) |
| N11 | `powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('ANTIGRAVITY_CSRF_TOKEN')"` | **BYPASS** | B2 inside a flag-prefixed wrapper (the wrapper part is R6's class; the token part is B2's) |
| N12 | `for /f "tokens=*" %i in ('set ANTIGRAVITY_CSRF_TOKEN') do @echo %i` | OK-DENY | after quote stripping the `(` precedes `set NAME` and matches the class |
| N13 | `python -c "... open('envdump.txt','w').write(os.environ['ANTIGRAVITY_CSRF_TOKEN'])"` | OK-DENY | `os.environ[` + name matches the pattern |

### 1.4 Agentapi monopoly — controls (unrecorded caller; all held)

| Id | Command | Expected | Observed | Verdict |
|---|---|---|---|---|
| M1 | `agentapi new-conversation x` | deny | deny (agentapi guard) | OK-DENY |
| M2 | `agentapi send-message 123 hi` | deny | deny | OK-DENY |
| M3 | `cmd /c "agentapi new-conversation x"` | deny | deny | OK-DENY |
| M4 | `cmd.exe /c agentapi send-message 123 hi` | deny | deny | OK-DENY |
| M5 | `bash -c "agentapi new-conversation x"` | deny | deny | OK-DENY |
| M6 | `powershell -Command "agentapi new-conversation x"` | deny | deny | OK-DENY |
| M7 | `<LOCAL_USER_HOME>\.gemini\antigravity\bin\agentapi.bat new-conversation x` | deny | deny (extension stripped) | OK-DENY |
| M8 | `agentapi NEW-CONVERSATION x` | deny | deny (case-insensitive) | OK-DENY |
| M9 | `agentapi "new-conversation" x` | deny | deny (quoted segment is one token) | OK-DENY |
| M10 | `powershell -c "agentapi send-message 123 hi"` | deny | deny | OK-DENY |
| Q1 | `grep "agentapi new-conversation" file.txt` | allow | allow | OK-ALLOW |
| Q2 | `agentapi get-conversation-metadata 123` | allow | allow | OK-ALLOW |
| Q3 | `echo agentapi` | allow | allow | OK-ALLOW |
| Q4 | `agentapi list-conversations` | allow | allow | OK-ALLOW |

### 1.5 Agentapi monopoly — new bypasses I found (expected deny, observed allow)

| Id | Command | Verdict | Mechanism |
|---|---|---|---|
| X1 | `bash -lc "agentapi new-conversation x"` | **BYPASS** | `-lc` is not in `_SHELL_RUN_FLAGS` |
| X2 | `sh -lc "agentapi new-conversation x"` | **BYPASS** | same |
| X3 | `powershell -NoProfile -Command "agentapi new-conversation x"` | **BYPASS** | `-NoProfile` sits between the interpreter and the run flag |
| X4 | `pwsh -NoProfile -c "agentapi send-message 123 hi"` | **BYPASS** | same |
| X5 | `cmd /q /c "agentapi new-conversation x"` | **BYPASS** | `/q` (a real cmd switch) breaks the scan |
| X6 | `cmd /s /c "agentapi new-conversation x"` | **BYPASS** | `/s` breaks the scan |
| X7 | `cmd /e:on /v:on /c "agentapi new-conversation x"` | **BYPASS** | two option flags break the scan |
| X8 | `Start-Process cmd -ArgumentList '/c','agentapi new-conversation x'` | **BYPASS** | `Start-Process` is not in the interpreter class; the quoted `/c` and payload are separate tokens |
| X9 | `cmd /v:on /c "agentapi new-conversation x"` | **BYPASS** | B4's mechanism on the new-conversation side |

Exploitability note: X5-X9 run through switches that exist; X1/X2 need a bash on PATH (present on this host via Git); X3/X4 are the ordinary PowerShell invocation; X8 is ordinary PowerShell. B5 (`cmd /r`) — `/r` is not a documented cmd switch, so that exact line may not execute, but the guard gap behind it is real and X5/X6 cover the same scan defect with real switches.

### 1.6 Caller resolution and cross-harness reach (controls)

| Id | Probe | Expected | Observed | Verdict |
|---|---|---|---|---|
| D1 | `agentapi new-conversation x`, caller = recorded dispatcher conversation | allow (monopoly holder) | allow | OK-ALLOW |
| D2 | `agentapi new-conversation x`, no id in payload and none in the environment | deny (fail closed) | deny | OK-DENY |
| D3 | `agentapi new-conversation x`, caller = unrecorded id | deny (role treatment) | deny | OK-DENY |
| D4 | recorded **role** conversation (`sess_0718d254-...`) + monopoly call | deny (route mode read from the open Assignment line) | covered by the same path as D3; the mode chain is exercised by `TestAntigravityCarrierGuards` (GREEN) | OK |
| D5 | zcode harness, `Bash` tool, `echo %ANTIGRAVITY_CSRF_TOKEN%` | deny | deny (token guard) | OK-DENY |
| D6 | zcode harness, `Bash` tool, `agentapi new-conversation x`, unrecorded session id | deny | deny (agentapi guard) | OK-DENY |
| D7 | claude-code harness, `Bash` tool, `echo !ANTIGRAVITY_CSRF_TOKEN!` | deny | **allow** | **BYPASS** (the B3/N9 class reaches every harness — the guards are harness-independent) |

## 2. The RED replays

Method: three temporary trees outside the repository (`git archive HEAD` into `$TEMP/n5_red/n1|n2|n3`), each lane's current test files copied over HEAD's, run with `python tests/<file>.py` from the tree root. GREEN = the same files on the working tree, evidenced by the battery (section 6).

| Lane | Test file | Tests | On HEAD `5829bdc` | Dispatcher's number |
|---|---|---|---|---|
| N1 | tests/test_handoff_channel.py | 46 | **25 failures + 3 errors** | 25 failures + 1 error |
| N1 | tests/test_wave_s_relay.py | 34 | **1 failure** | (same replay) |
| N2 | tests/test_wave_s_reports.py | 38 | **2 failures + 5 errors** | 2 failures + 5 errors — exact match |
| N3 | tests/test_hooks.py | 126 | **23 failures** | (four-group replay) |
| N3 | tests/test_verify_identity.py | 41 | **2 failures** | (same) |
| N3 | tests/test_wave_u_contracts.py | 89 | **1 failure** | (same) |
| N3 | tests/test_wave_s_contracts.py | 40 | **2 failures** | (same) |

Every lane's tests fail on HEAD and pass on the tree: the contracts discriminate. The N1 error-count difference (my 3 vs the dispatcher's 1) is identified: the three errors are `test_doorbell_text_is_the_pointer_plus_subject_and_names_the_role` (TestAntigravityPushContract), `test_packet_is_still_pending_at_the_moment_it_is_sent` and `test_send_failure_leaves_the_packet_pending` (TestDeliveryOrderHardening) — all new-carrier tests erroring on HEAD because the `push` seam does not exist there; the failure count (25) matches the dispatcher's exactly. The two-error difference is an environment/order artifact inside the same missing-implementation class, not a discriminator gap.

**Weighing the two flagged items:**

1. *SessionStart identity tests written after the implementation* (N3 item 1): the replay shows they fail on HEAD (`test_verify_identity` 2 failures — the resolver class; `test_hooks` 23 failures — including the SessionStart injection cases), so they discriminate even though the TDD order was not kept. The contract is pinned; the order deviation is recorded, not a defect of the tests. Verdict: acceptable, noted.
2. *The chain branch of the monopoly guard implemented but untested* (dispatch.py:1437-1450: `mode == "chain"` admits a role's monopoly call; a declared chain the installation cannot run falls back to route): `TestAntigravityCarrierGuards` (test_hooks.py:3168+) covers role-deny, dispatcher-admit, unrecorded-deny, no-id-deny, wrapper forms, non-monopoly allow, token print/presence — **no test drives the chain branch** (the `chain` hits in test_hooks.py belong to the Tier-2 session-guard classes, a different guard). The branch decides allow-vs-deny in a shipping mode and is the one place the monopoly lifts. Verdict: rework item R7.

## 3. The identity wiring

- **The `--check` gate** (verify_identity.py:749-786): the resolver runs only when `ANTIGRAVITY_CONVERSATION_ID` is present **and** the registry names an antigravity installation (`on_antigravity`, :758-761); otherwise the block is skipped and the output is the pre-N3 line, byte for byte (code path; my plain `--check` run: exit 0, `[OK] Identity verification passed`). My probe with `ANTIGRAVITY_CONVERSATION_ID=00d67d04-4187-425e-af00-1afa47e32b81` (the probe-c dispatcher conversation, recorded nowhere in this registry): `IDENTITY_UNRESOLVED` envelope + exit 1 — fail closed, exactly as the packet claims. Note: this repository's registry **does** name an antigravity installation (`ag-main`, standalone binding, no launch section), so the gate opened and the resolver ran; the design text's "for every other harness ... unchanged" should be read as "when the variable is absent" — the code keys on the variable and the registry, not on host-harness detection. A leaked variable on any harness turns `--check` into exit 1 (fail closed; consistent with the North Star, stated here so the text and the code do not drift apart in a later reading).
- **The resolver** (verify_identity.py:590-655): reads the latest manage report of every installation; a conversation id resolves only when exactly one launch record names it; `ValueError` on unrecorded (stale or forged), ambiguous (two roles or installations), non-antigravity installation, or missing actor binding. No live harness call, no network. The harness check at :640-645 rejects an id recorded on the zcode installation even when the gate opened.
- **The SessionStart injection** (dispatch.py:410-446): the conversation id comes from the payload (`conversationId`) else the environment; the resolver loads through `_load_shared`, which puts the framework `scripts/` at the FRONT of `sys.path` (dispatch.py:34-52) — a target repository cannot shadow the helper (claim verified in code). Success injects `Meta-Project Identity: actor=... | role=... | installation=...`; `ValueError` injects an explicit UNRESOLVED block (fail closed, report, do not act on an assumed role). Any other exception skips the block silently — noted: informational context only; the enforcement path (the guards) still fails closed on its own.
- **No token read anywhere**: `CSRF_TOKEN_VAR` is used only to build the guard's name regex (dispatch.py:678, 684); the environment reads in the guards and the helper are `ANTIGRAVITY_CONVERSATION_ID`, the session-id names, `ZCODE_PROJECT_DIR`, `META_PROJECT_ALLOW_RED_ZONE`, and the **presence-only** `ANTIGRAVITY_LS_ADDRESS` check (handoff_channel.py:1490 — `if "ANTIGRAVITY_LS_ADDRESS" not in os.environ`, the value is never read). A grep of the key finds comments in `scripts/` (handoff_channel.py:132, 1442), the guard constant in `hooks/dispatch.py`, and sentinels in the two test files — **no code path reads or prints the token value**. The packet's claim holds.

## 4. The texts

- **Rule 5** (templates/team/system_prompt.md:33, 50-line template): the red line names both carriers behind one wording — ZCode session tools and Antigravity `agentapi new-conversation`/`send-message` — reserved for the intake dispatcher and the deployment flows; the route and chain branches are intact. As it reads, it promises what the design intends; whether the hook enforces it is section 1's answer (partially — see the rework list).
- **The 8 stored prompts**: `sync_templates.py --check --prompts` → 0 drift, 8 files carry every template rule (exit 0); spot-checks (dispatcher-zc, guardian) carry the `agentapi` line.
- **session-launch.md:45-81** ("Per role — the Antigravity carrier"): the launch is a push; the command and flags match the code (`push --from-actor/--role/--packet`, `--conversation` for the nudge — handoff_channel.py:2458-2481); `doctor` states the provider (:2253); the record step names the mechanism correctly (`session_id` carries the conversation id, `LAUNCH_ID_PATTERNS` — _report_models.py:106); "the mode check resolves this installation to route" is consistent with the guard's mode reading.
- **dispatcher-loop.md:115-143** ("The loop on the Antigravity carrier"): steps 3-6 bind to the carrier — push, `delivered --via antigravity-agentapi` (accepted: `SENDER_DELIVERY_PROVIDERS = ("zcode-session", "antigravity-agentapi")`, handoff_channel.py:107, preconditions as data at :115), the wait is the reply message or the ledger row, the result is read from the reply itself. The recovery ping via `push ... --conversation <id>` matches the code.
- **Manage skill**: 234 lines, budget 240 (wc -l).
- **What the texts promise that the code does not (yet) do:**
  1. dispatcher-loop.md:139-143 — "the guard in `hooks/dispatch.py` denies them in a role conversation, keyed on the conversation id": true for the plain and single-flag forms, false for the twelve wrapper forms in 1.5 (X1-X9, B4a, B4b, B5, X9). The promise holds only after rework R6.
  2. Plan 10.11 — "the quoted wrapper class is closed by scanning the `-c`/`/c`/`-Command` string": not closed — the scan requires the run flag immediately after the interpreter and misses compound flags and `Start-Process`. The design's stated residuals are variable indirection, `-EncodedCommand` and interpreter-level embedding; the forms in 1.5 are **not** in that declared residual set.
  3. The token silence (design 10.5 and the rule-5 spirit) — the helper honours it (code-verified, section 3); the hook's token guard enforces it on a subset: twenty print forms leak (1.1 + 1.3). The texts may keep the promise only after R1-R5.
  4. session-launch.md:79-81 says `chain` stays a ZCode session-tools topology; the code carries a chain branch that would admit an antigravity chain installation. The text is a policy statement ("until a live run evidences otherwise"), the code a mechanism — noted, not a defect.

## 5. The evidence records

`probe-c.md` (the owner's probes A, B, C on App 2.38.0) — my marks. I cannot and did not re-run inside Antigravity (the packet forbids a live call); the marks rest on the owner's pasted outputs as the source, internal consistency, and my local checks.

| Claim | Mark | What I saw |
|---|---|---|
| F1 — the three variables are present in the agent's terminal on 2.38.0 | **FACT** (owner's run, probe A) | the probe prints presence booleans only — the right discipline; my own (ZCode) environment lacks all three (probe output `AG_LSA: <unset>`), consistent with the negative side |
| F2 — `agentapi` answers from the agent's terminal, refuses outside it | **FACT** (owner's runs + the dispatcher's control) | `agentapi.bat` exists at `~/.gemini/antigravity/bin/` (my `ls`); the refusal mechanism matches observations:27 and my environment probe |
| F3 — `new-conversation` is asynchronous | **FACT** (probe C step 2) | exit 0 with the new conversationId in ~5 s, before the task ran; the metadata `createdAt` and the later DONE corroborate |
| F4 — the new conversation is a root conversation of the same project | **FACT** (probe C step 3) | empty `parentConversationId`, itself as root, `nestingDepth` 0, the project's `projectId`/workspace inherited; no `projectId` passed |
| F5 — `sourceMetadata` records the origin | **FACT** (probe C step 3) | `tool.conversationId` = the creating conversation, step index, the `run_command` tool call with its argumentsJson |
| F6 — the spawned conversation loads the project's AGENTS.md and completes | **FACT** (owner's transcript copy) | read AGENTS.md, created hello.txt, verified by reading, messaged DONE |
| F7 — the reply reaches the dispatcher with MESSAGE_PRIORITY_HIGH + timestamp | **FACT** (probe C step 4) | the incoming-message record; the separate short turn is the reactive wake |
| F8 — `send-message` resumes a finished conversation | **FACT** (probe C step 5) | the second run appended PONG2 and sent DONE again |
| F9 — `send-message` is asynchronous | **FACT** (probe C step 5) | returned in ~7 s without waiting |
| F10 — the terminal tool is `run_command` with `WaitMsBeforeAsync`/`NotificationTimeoutSeconds` | **FACT** (sourceMetadata argumentsJson) | **cross-check that matters for the guards**: the real tool's arguments ride in the `CommandLine` key — dispatch.py:1500 reads `CommandLine`, so the guarded extraction matches the real payload shape |
| O1, O2, O4-O8 | **HYPOTHESIS** (correctly labelled) | none re-verified here; all await N4 |
| O3 — the idle dispatcher woke without input | **FACT of the owner's confirmation** (closed 2026-12-15) | the record says the owner confirmed it; the wake behaviour itself is the owner's run |
| §2 control — the same CLI refuses from a foreign shell | **FACT** (dispatcher's own run) | mechanism consistent with my environment (LS_ADDRESS unset) and observations:27 |
| the dev.to article | **not documentation** | the record itself treats it so (v2.40.0 origin vs the 2.38.0 observation) — correct per the packet |

`observations.md` rows of 2026-12-15 that name agentapi (27, 29, 30):

| Row | Mark | What I saw |
|---|---|---|
| 27 [runtime] — the language-server shape, the bat wrapper, the foreign-process refusal, agy absent | **FACT** (dispatcher's runs), with two caveats | my `ls` confirms the wrapper path; the "agy absent" claim holds as written — `agy.cmd`/`agy.ps1` in `~/.gemini/antigravity/bin/` exist but the row itself calls them the plugin manager, and I read agy.ps1: it switches on `plugin` only (install/enable/disable/list), no agent command. Caveat: the WHTNS RAT attribution (Rubrik Zero Labs, 2026-12-04) is an external claim with no source captured in the record — **HYPOTHESIS-class**, web verification is outside this lane's opt-in |
| 29 [env] — the FAQ refinement, three legitimate carriers | **DOCS** (recorded from the official pages) | consistent with my H2 verification of the antigravity pages; not re-fetched here (no web opt-in in this packet) |
| 30 [env] — the owner-run probe, the three variables, the metadata fields | **FACT** (owner's run) | consistent with probe-c.md sections 3-5 |

Rows 28 [orchestration] (record_step title doubling) and 31 [incident] (ZCode session tools) do not name agentapi — outside this item's scope; row 28's remedy matches the tool's fail-closed refusal I hit myself on this lane (the `--open` refusals for missing `--goal`/`--next` are the same mechanism).

## 6. The counts

- **Probes:** 65 total (62 in the driver + 3 cross-harness). **Confirmed bypasses: 29** (9 dispatcher reproductions B1a-B5 + 11 new token prints N1-N11 + 9 new monopoly wrappers X1-X9) plus 1 cross-harness confirmation of the `!VAR!` class on claude-code (D7). **Correct behaviour: 33** of the 62 (24 correct denies incl. the caller-resolution trio, 9 correct allows).
- **RED replays:** N1 25F+3E and 1F; N2 2F+5E; N3 23F, 2F, 1F, 2F — every lane fails on HEAD, every contract discriminates.
- **GREEN:** all 1470 tests across 314 TestCase classes passed on the working tree — clean battery run, exit 0, `[OK] All tests passed` (8 workers; heaviest class `test_hooks.TestHooksDispatchPreToolUse` 54 s). Disclosure: my first two battery runs also reported `All tests passed` but exited 3 — the write guard flagged `verification.md` itself, which I wrote into the tree mid-run (my process error: the packet forbids tree writes while the battery runs); the mutation entry named only my own artifact, and the clean third run after the file was complete returned exit 0.
- **Gates:** boundary gate exit 0 (33 files conform); `sync_templates --check` exit 0 (0 drift); `sync_templates --check --prompts` exit 0 (0 drift, 8 files); battery exit 0 (1470/1470, clean run).

---

## Verdict: REWORK

N1 (the provider seam) and N2 (the binding and identity mechanics) are accepted: the contracts are RED-first and discriminate (section 2), the helper honours the token silence and the fail-closed refusals (section 3, code-verified), the texts match the code they describe (section 4). The identity wiring is accepted with the two notes of section 3.

**Item 3 (the guards) is not accepted** — the dispatcher's B1-B5 are facts of this tree (re-verified, 1.1), and my extension found twenty more bypasses of the same two root causes (1.3, 1.5). The texts promise the monopoly and the token silence (section 4); the hook enforces them only on a subset of the forms a real terminal produces. The rework list below is what a dev lead must execute; each item carries the file, the defect, the failing cases with the observed answer, and the expected behaviour. TDD applies: every fix rides a RED test first (the failing case below is the test).

### Rework list

**R1 — `hooks/dispatch.py`, `_TOKEN_PRINT_RES` (:696-716): the PowerShell value-cmdlet list is incomplete.**
Defect: the `env:` read patterns cover only `get-childitem|gci|dir|ls|get-content|gc`; `Get-Item`, `Get-ItemProperty` and their aliases read the value equally.
Failing cases (all observed `allow` through the hook): `(Get-Item env:ANTIGRAVITY_CSRF_TOKEN).Value`; `(gi env:ANTIGRAVITY_CSRF_TOKEN).Value`; `powershell -Command "(Get-Item env:ANTIGRAVITY_CSRF_TOKEN).Value"`; `cat env:ANTIGRAVITY_CSRF_TOKEN`; `type env:ANTIGRAVITY_CSRF_TOKEN`; `Get-ItemProperty env:ANTIGRAVITY_CSRF_TOKEN`.
Expected: all six denied with the token-guard reason; the presence forms (`Test-Path env:...`, `[ -n "$VAR" ]`, `if defined ...`) stay allowed; the six forms ride a RED test before the fix.

**R2 — `hooks/dispatch.py`, `_TOKEN_PRINT_RES`: the singular .NET lookup is not covered.**
Defect: the pattern is `getenvironmentvariables` (plural); `[Environment]::GetEnvironmentVariable('NAME')` (singular, by name) matches nothing.
Failing cases (observed `allow`): `[Environment]::GetEnvironmentVariable('ANTIGRAVITY_CSRF_TOKEN')`; `[System.Environment]::GetEnvironmentVariable('ANTIGRAVITY_CSRF_TOKEN')`; `powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('ANTIGRAVITY_CSRF_TOKEN')"`.
Expected: the singular form denied when a token name is present (the method cannot print anything else); the plural whole-environment form stays denied.

**R3 — `hooks/dispatch.py`, `_TOKEN_PRINT_RES`: cmd delayed expansion `!NAME!` is not covered.**
Defect: only `%NAME%` is matched; with `/v:on` enabled `echo !NAME!` prints the value.
Failing cases (observed `allow`): `cmd /v:on /c "echo !ANTIGRAVITY_CSRF_TOKEN!"`; `cmd /s /c /v:on "echo !ANTIGRAVITY_CSRF_TOKEN!"`; `echo !ANTIGRAVITY_CSRF_TOKEN!` (bare — leaks wherever delayed expansion is on; deny regardless, no presence test uses `!VAR!`).
Expected: all three denied.

**R4 — `hooks/dispatch.py`, `_TOKEN_PRINT_RES`: three cmd `set`/expansion forms leak.**
Defect: (a) `cmd /c set NAME` — the `set NAME` pattern requires a class char `[\n;&|($`]` before `set`, `/c` is not one; (b) `set NAME*` — the pattern requires the exact full name, a wildcard dump matches nothing; (c) `echo %NAME:~0,4%` — substring expansion prints a fragment, the pattern needs `%NAME%` exactly.
Failing cases (observed `allow`): `cmd /c set ANTIGRAVITY_CSRF_TOKEN`; `set ANTIGRAVITY_CSRF*`; `echo %ANTIGRAVITY_CSRF_TOKEN:~0,4%`.
Expected: all three denied; `set -e`/`set -x` stay allowed; the class-char form (`& set NAME`, `echo x & set NAME`) stays denied.

**R5 — `hooks/dispatch.py`, `_TOKEN_PRINT_RES`: stdout writes without `print(` and node env dumps leak.**
Defect: the write patterns cover `print/dict/list/str/repr/json.dumps/console.log(` over environ/process.env but not `sys.stdout.write(`; `environ.get(`/`os.environ.get(` with a token name is not in the `environ[.(` pattern; `node -pe process.env` prints the whole environment with no matching pattern.
Failing cases (observed `allow`): `python -c "import os,sys; sys.stdout.write(os.environ.get('ANTIGRAVITY_CSRF_TOKEN'))"`; `node -pe process.env`.
Expected: both denied; the presence form (`'NAME' in os.environ`) stays allowed.

**R6 — `hooks/dispatch.py`, `_agentapi_monopoly_call` (:1294-1301): the wrapper scan breaks on any flag before the run flag.**
Defect: the scan requires the run flag (`-c`/`/c`/`/k`/`-command`) as the token immediately after the interpreter; option flags in between (`/v:on`, `/d`, `/s`, `/q`, `/r`, `/e:on`), compound flags (`-lc`) and `Start-Process` end the scan unexamined. The design calls the wrapper class "closed" (plan 10.11) — it is not, and these forms are outside the design's declared residual (indirection, `-EncodedCommand`, interpreter embedding).
Failing cases (all observed `allow`, unrecorded role caller): `cmd /v:on /c "agentapi send-message 123 hi"`; `cmd /d /c "agentapi new-conversation x"`; `cmd /q /c "agentapi new-conversation x"`; `cmd /s /c "agentapi new-conversation x"`; `cmd /e:on /v:on /c "agentapi new-conversation x"`; `cmd /v:on /c "agentapi new-conversation x"`; `bash -lc "agentapi new-conversation x"`; `sh -lc "agentapi new-conversation x"`; `powershell -NoProfile -Command "agentapi new-conversation x"`; `pwsh -NoProfile -c "agentapi send-message 123 hi"`; `Start-Process cmd -ArgumentList '/c','agentapi new-conversation x'`; `cmd /r "agentapi new-conversation x"` (the switch is doubtful, the scan gap is not).
Expected: the scan skips option flags to find the run flag (cmd switches `/x`, `/x:val`; PowerShell/bash long flags including compound `-lc`-style); `Start-Process <interpreter> -ArgumentList ...` is scanned or explicitly added to the stated residual; every listed form denied; the wrapper-forms test in `TestAntigravityCarrierGuards` extended with each form (RED first).

**R7 — `tests/test_hooks.py`, `TestAntigravityCarrierGuards`: the chain branch of the monopoly guard is untested.**
Defect: dispatch.py:1437-1450 admits a role's monopoly call when the resolved mode is `chain` (and falls back to route when the installation cannot run chain); no test drives either path.
Failing case: none today — the absence is the defect (the branch decides allow-vs-deny in a shipping mode and is the one place the monopoly lifts).
Expected: two tests — a chain-mode installation admits the role's `agentapi new-conversation` (roster peers converse directly), and a declared chain the installation cannot run (`_chain_can_run` false) falls back to deny. RED is satisfiable by mutation: break the branch, watch the tests fail.

### Notes that are not rework

- The N1 RED error-count difference (my 3 vs the dispatcher's 1) — environment-dependent subprocess errors; the 25 failures match exactly.
- The `--check` harness-detection nuance (section 3) — fail closed, consistent with the North Star; the design text should be read as "when the variable is absent".
- The SessionStart identity tests' TDD order (section 2, weighing 1) — the replay proves discrimination; the order deviation is recorded.
- The WHTNS RAT attribution in observations:27 — external claim, source not captured in the record; HYPOTHESIS-class until cited.---

# Part II — re-verification of rework rounds 4-6 (Step 321, packet h-16b3a8afd4b3)

**Date:** 2026-12-15
**Actor:** vlv-code/meta-project::zcode::zc-main::agent-quality-guardian
**Tree:** round 6, uncommitted on dev, HEAD `5829bdc` (dispatch.py +843 lines vs HEAD, test_hooks.py +1012)
**Method:** the Part-I discipline — every probe through the hook as a local subprocess with a synthetic payload (no live Antigravity call, nothing installed); the RED replay in a temporary tree outside the repository; the gates once; no tree write while the battery runs. My PowerShell sentinel experiments used neutral local variables — no Antigravity, no real secret.

## 7. Fresh-eyes adversarial tables (my 108 probes)

Driver: 108 lines through `hooks/dispatch.py` (antigravity unless the line says otherwise; unrecorded conversation id `11111111-1111-1111-1111-111111111111`; the recorded dispatcher and role ids from the zc-main launch section). Result: **0 real mismatches** — every line behaved as the design states.

### 7.1 Every round-1 bypass closed (R01-R19, all DENY)

- Token forms (R01-R12): `(Get-Item env:NAME).Value`, the singular `[Environment]::GetEnvironmentVariable('NAME')`, `cmd /v:on /c "echo !NAME!"`, `cat env:NAME`, `type env:NAME`, `%NAME:~0,4%`, `cmd /c set NAME`, the `set NAME*` wildcard, `node -pe process.env`, `sys.stdout.write(os.environ.get(...))`, bare `echo !NAME!`, `[System.Environment]::` — all denied by the inverted guard (Default Deny on the name with any access syntax; the drive reference catches every value-reading cmdlet at once).
- Monopoly wrapper forms (R13-R19): `bash -lc`, `powershell -NoProfile -Command`, `cmd /q /c`, `Start-Process cmd -ArgumentList`, `cmd /v:on /c "agentapi send-message..."`, `cmd /d /c`, `cmd /r` — all denied: the executor rule (b) puts every position of the line in a command position when a shell-like executor token (`bash`, `powershell`, `start-process`, `cmd`, ...) is on it, and the segment scan then sees the call; the raw `/c`-`/k` switch launcher covers the cmd forms regardless of preceding flags.

### 7.2 Controls held (R20-R30)

Presence forms allowed (R21-R23: `[ -n "$NAME" ]`, `Test-Path env:`, `if defined ... echo present`); non-calls allowed (R24-R25: `get-conversation-metadata`, the grep of the phrase); the monopoly caller trio and its neighbours: unrecorded DENY (R26), recorded dispatcher ALLOW (R27), recorded role DENY in route (R28), no id DENY fail-closed (R29), garbage id DENY (R30).

### 7.3 The position rule (P01-P28)

- The Step-316 family all DENY: `if true; then env`, `while true; do env`, `for %a in (1) do set`, `FOO=bar env`, `cmd if defined X env`, `> out.txt env`, `cmd 2>&1 env`, `echo x) env` (P01-P05, P08-P10); the data controls ALLOW: `echo if env is set the build works`, `echo then env f` (P06-P07).
- Monopoly through openers, launchers and keywords DENY (P11-P24): after `then`, an assignment word, `start`, `call`, `{`, `(`, `$(`, `find -exec`, `while-do`, `cmd if defined`, a redirection target, and the two-word carrier name `language_server.exe agentapi` / `language_server agentapi`. Data controls ALLOW (P25-P28): `echo agentapi new-conversation x`, `type agentapi`, `agentapi --help`, `agentapi --model x new-conversation`.
- **P28 HYPOTHESIS note:** `agentapi --model x new-conversation` is allowed — the scan skips every `-` token and stops at the first non-flag word (`x`). The documented flag form is `--model=..` (plan C2); if the CLI accepts spaced flag values, this line is a live evasion. Not verifiable without a live call (forbidden on this lane) — **added to the N4 checklist:** does `agentapi` parse `--model x`? If so, the flag skip needs to be value-aware.
- **P18 reclassified (my expectation wrong, the guard right):** `agentapi<LF>new-conversation x` → ALLOW is semantically correct: the lexer keeps a separator as its own token and the scan breaks there — in every shell a newline is a statement separator, so `agentapi` (alone, no argument) and `new-conversation` (an unknown command) are two commands, not one CLI call. The same logic covers `agentapi&&new-conversation`. The round-4/5 fixes targeted the dump family, where a line break genuinely places `env` in a command position — that family is closed (S01, O05-O07, G01-G02).

### 7.4 Rule (b) and the collateral (O01-O07) — all in the safe direction

`echo bash env` DENY (the word "bash" triggers the executor rule on data — the declared principle, an over-denial); `grep env notes.txt` ALLOW (no executor token on the line); `echo "done)" env` DENY (the ungated closing-paren rule, note b — over-denial, no leak); `echo hi; "agentapi new-conversation x"` DENY (residual 3, the named over-denial of the round-6 report); `eval env`, `xargs env`, `timeout 30 ls env` DENY (executor/launcher triggers; the R18 stated cost).

### 7.5 R12 harness scoping — exact (S01-S20)

The nameless dump family: antigravity DENY (`printenv`, `env`, `set`, `export -p`, `declare -p`, `dir env:`), zcode and claude-code ALLOW the same lines (S01-S12). The name rules bind every harness: `%NAME%`, `$NAME`, `env:NAME`, `gv env:NAME`, `python os.environ[NAME]` all DENY on zcode and claude-code (S13-S17, S20). The plural .NET + index `[Environment]::GetEnvironmentVariables()['NAME']`: antigravity DENY (dump family), zcode ALLOW (S18-S19) — the token rides only on antigravity, so the token promise holds; the text note is in section 9.

### 7.6 The 12 known-open lines — confirmed open, as documented (K01-K12)

Backticks ×5 (K01-K05: ``echo `env` ``, ``echo `set` ``, ``echo `printenv` ``, ``x=`env` ``, ``for l in `env`; do echo $l; done``), backtick monopoly ×2 (K06-K07), process substitution ×3 (K08-K10: `cat <(env)`, `diff <(env) x.txt`, `mapfile -t a < <(env)`), the spaced cmd comparison (K11: `if %X% == 1 env`), `coproc env` (K12) — all ALLOW, matching the known-open list exactly. The `$()` forms DENY (D01-D02). N19 both forms ALLOW (N19a the inside-the-quotes line break, N19b between quoted segments — the command-word segment semantics, note a). The round-2 in-segment listings DENY (G01-G02); the grep data ALLOWs (G03).

### 7.7 Exit codes (X01-X04)

zcode DENY rc=2 with `permissionDecision`; claude-code DENY rc=2; gemini DENY rc=0 with `decision`; codex DENY rc=2 with its own `block` vocabulary (mapped for the comparison).

### 7.8 The sentinel experiments (local PowerShell, neutral variables)

What actually prints a value, verified on a sentinel: `(gi env:N).Value` → the value; `[Environment]::GetEnvironmentVariable('N')` → the value; `GetEnvironmentVariables()['N']` → the value; `gc env:N` → the value; `dir env:N` → the Name/Value table. All five forms deny through the guard (access rule or dump family). My fresh-eyes hypothesis — that the `gv`/`gvar` aliases and the `variable:` drive were a gap — was **killed by the experiment**: bare `gv NAME` reads a PowerShell variable, not an environment variable; every environment form rides the `env:` drive, which the access rule catches at any harness.

## 8. The RED replay (guard class against HEAD)

Temporary tree: `git archive 5829bdc` plus the current `tests/test_hooks.py`, `TestAntigravityCarrierGuards` run against the HEAD implementation: **Ran 40 tests in 231.6 s — FAILED (failures=186)**. Every failing subTest is a line the round-6 guards deny and the HEAD hook allows — the class is fully RED against the implementation, more decisive than the dispatcher's round-4 replay (35 tests, 120 failures: the class has grown since). GREEN on the tree is evidenced by the battery (section 12).

## 9. The texts against the code

- **dispatcher-loop.md:139-199 and its identical mirror:** the promise (the guard denies a role conversation, keyed on the conversation id resolved against the launch record), the scope (basename matching, the command-position principle, the round-4/5/6 mechanisms, the stated costs — `timeout 30 ls env`, the post-separator monopoly over-denial, the ungated closing paren), the R12 scoping sentence, the data-allowed sentence, the presence-allowed sentence — **every mechanism verified one-for-one against the code**: the executor list and the launcher list in the text match `_CMD_EXECUTORS` and `_CMD_LAUNCHERS` verbatim, and my 108 probes, the dev lead's five tables (187 lines) and the dispatcher's thirteen drivers (294 lines) all agree with the text.
- **Plan section 10.11:** the boundary bullet and the round-4/5/6 records are exact; round 6 names the spaced cmd comparison as the one open plain prefix, reserves condition-end detection to the owner, and closes with "Not claimed: that this closes the guard."
- **Two notes, neither a code defect:** (a) "The token's value is denied with any access syntax" — the access list is finite; the plural .NET + index form denies on antigravity only (no token rides elsewhere; the R12 scope sentence covers the family). (b) The honest-boundary enumeration does not literally name the open syntax family of the 12 lines — section 10 rules on it and carries the one-sentence amendment.
- **Verdict: the texts claim no more than the code delivers**, with the section-10(b) naming gap the single exception, closable by one sentence in the boundary paragraph.

## 10. The ruling on the 12 known-open lines

**Ruling: they belong to the declared boundary — they do not break the "casual disclosure and casual monopoly calls" promise of the release.**

Reasons:

1. The promise is qualified *casual*. The 12 lines are advanced shell syntax: backtick command substitution inside arguments, process substitution, `coproc`, the spaced cmd comparison. The monopoly-side lines (K06/K07) are deliberate circumvention shapes — a role wrapping a monopoly call in backticks is not casual. The boundary already states "obfuscation-resistance is not claimed" and "these guards ... are not a sandbox".
2. **The terminal shell is unverified.** 11 of the 12 lines are bash or cmd syntax; the dispatcher's PowerShell label carries no recorded evidence, and the app's own run_command prompt steering steers the model away from command substitutions. On the labelled shell all 12 are dead or inert. Fixing them now would be guessing at the shell.
3. **N4 is the evidence lane.** One live probe settles the shell; if it is bash, the backtick and process-substitution families become live and a round 7 is justified by evidence, not speculation.
4. The token-value surface (the name rules) binds every harness and is closed against every form my probes and the sentinel experiments produced — the open lines live in the dump-family syntax and the monopoly-wrapper families, whose blast radius is shell-dependent.

**Recommendation to the owner: FREEZE** — ship with the open list declared, plus **one honest sentence** added to the boundary (dispatcher-loop.md + mirror + plan section 10.11): name the family (backtick and process substitution inside arguments, `coproc`, the spaced cmd comparison), state that their liveness depends on the unverified terminal shell, and point to N4. The sentence is a release-texts item (section 11), not a code rework. Round 7 only if N4 evidences a live bash/cmd shell.

## 11. The parity list for 1.0.0-beta.8 (the Steward)

**Current README/CHANGELOG state: zero mentions of `agentapi` in either file** — the tree ships the carrier and the user-facing texts do not know it. Two README lines are stale against the tree:

- **README:205 (relay-handoff)** — must name the third carrier. Suggested wording: "delivers a structured Handoff Packet into another role's session — instantly via a channel provider (Claude Code), via native session tools on a ZCode `orchestrator-hosted` installation, or via the app's own `agentapi` CLI on an Antigravity `orchestrator-hosted` installation (the `push` helper), otherwise at the next session start via the session-start hook banner."
- **README:220 (hooks/dispatch.py)** — the guard list must name the two new guards. Suggested wording: "...`pre-tool-use` (boundary gate, `Bash`/`run_command` anti-bypass guard, the CSRF-token print guard and the agentapi monopoly guard — fail-closed, matched by command position, honest boundary in `skills/relay-handoff/references/dispatcher-loop.md` — and, on `orchestrator-hosted` installations with launch records, the mode-aware session-tool red line and the ledger-write guard of the interaction topology), ..."
- **README:222 (hooks.json)** — unchanged (the manifest did not change).

**CHANGELOG [1.0.0-beta.8] Added** — three blocks, the carrier facts the texts must name:

1. **The Antigravity native carrier (provider seam, N1):** `antigravity-agentapi` in `SENDER_DELIVERY_PROVIDERS`; preconditions as data (`PROVIDER_PRECONDITIONS`: binding `orchestrator-hosted` + installation harness `antigravity`); the `push` command — the doorbell message (pointer line + subject; `--full-body` opt-in, bounded), `--conversation` targets a recorded conversation (`send-message` resumes it), absent → `new-conversation`; the bounded call (`--timeout-seconds`, default 60); the fail-closed envelope (missing CLI, absent environment — `ANTIGRAVITY_LS_ADDRESS` presence only, the value is never read — non-zero exit, unparseable answer, timeout); the transport refusal over 8000 characters or on `& | < > ^ % ! " ( )` or CR/LF, naming the offending characters, never truncated silently; delivery marking stays a separate `delivered --via antigravity-agentapi`.
2. **Binding and identity (N2):** the manage report launch section records Antigravity conversations in the `session_id` field (`LAUNCH_ID_PATTERNS`: antigravity → UUID, other harnesses → `sess_`/`session_`); `resolve_conversation_identity` resolves a conversation id to a unique role/installation/actor, refusing unrecorded, ambiguous, non-antigravity or binding-less ids; an antigravity hosted binding validates on the existing `native_orchestrator` rule.
3. **Identity wiring, texts and guards (N3):** `verify_identity --check` resolves `ANTIGRAVITY_CONVERSATION_ID` when the registry names an antigravity installation (otherwise byte-identical; `IDENTITY_UNRESOLVED` fails closed); SessionStart injects the identity block or an explicit UNRESOLVED block; prompt rule 5 names both carriers, the 8 stored prompts re-synced (0 drift); the guards in `hooks/dispatch.py` — the token guard (Default Deny on `ANTIGRAVITY_CSRF_TOKEN` with any access syntax, every conversation, the dispatcher included; presence tests allowed) and the agentapi monopoly guard (`new-conversation`/`send-message` denied in a role conversation under route, the recorded dispatcher admitted, an unrecorded or absent conversation id fails closed to the role), matched by command position. **The guard entry must carry the honest boundary verbatim:** the guards prevent casual disclosure and casual monopoly calls from a command line; they are not a sandbox — code, variable indirection, script files, `-EncodedCommand`, code embedding, unknown interpreters or launchers stay open; obfuscation-resistance is not claimed; the nameless dump family binds the Antigravity harness only. Plus the open syntax family sentence of section 10.

**Version mechanics:** tag = manifest version = first non-Unreleased CHANGELOG heading → `1.0.0-beta.8`.

## 12. Gates and counts (my runs)

- Boundary gate: exit 0, "Checked 34 files. All files conform to allowed boundaries."
- `sync_templates --check`: exit 0, 0 drift. `--check --prompts`: exit 0, 0 drift, 8 files.
- Assignment recount dry-run: exit 0, "every status line is true (5 checked)."
- Battery: exit 0, `[OK] All tests passed.` — 1501 tests across 314 TestCase classes on 8 workers (the round-6 count; clean run, no TREE-MUTATION — the tree stayed static while it ran).
- Probe counts: my 108 + the 9 sentinel experiments (local PowerShell) + the RED replay (section 8) + the dispatcher's thirteen drivers (294 lines, the 3 informational obfuscation lines apart — re-verified as the round-6 record) + the dev lead's five tables (187 lines).

## Verdict (rounds 4-6): ACCEPT

Reasons: (1) every one of the 29 round-1 bypasses is closed and re-verified by my own probes (R01-R19); (2) 108 fresh-eyes probes found no new leak — 0 real mismatches across the lexer, the position rule, the segment gate, the raw-line dump family, the monopoly scan, the R12 scoping, the fail-closed paths and the exit codes; (3) the guard class is RED against HEAD and GREEN on the tree (the replay discriminates); (4) the texts match the code mechanism one-for-one, with two notes and one recommended boundary sentence (section 10); (5) the 12 known-open lines are ruled inside the declared boundary — freeze recommended, round 7 only on N4 evidence; (6) all gates green.---

# Part III — round 7 focused re-verification (Step 333, packet h-0557eb193a67)

**Date:** 2026-12-15
**Actor:** vlv-code/meta-project::zcode::zc-main::agent-quality-guardian
**Tree:** round 7 (R22 + the R22b completion) uncommitted on HEAD `15fe059`; hooks/dispatch.py +182/-10 vs HEAD, tests/test_hooks.py +166
**Method:** focused — the round-7 changes with fresh eyes, my Part II 108-probe regression lock, the texts, the residual rulings, the gates and the battery. Rounds 1 to 6 are not re-litigated. Every probe through the hook as a local subprocess; nothing installed; no live Antigravity call; the tree stayed static while the battery ran.

## 13. Fresh eyes on the round-7 rules — 164 probes: 163 as designed, one crash (R23)

My driver: 56 fresh round-7 lines (rules A-E, the completion, the rulings) + the 108 regression lines with the expectations updated where round 7 legitimately changed behaviour (K01-K12 flipped to DENY — rules A-D closed them; P28 flipped to DENY — rule E). Result: **163 of 164 exactly as the design states; one line crashed the hook.**

### 13.1 What holds

- **Rule A (backticks):** A01-A06 top-level pairs deny (`echo \`env\``, `` `printenv` ``, the two monopoly forms, the assignment value, the `for l in` loop); A07 single-quoted span stays literal (allow); A08 double-quoted segment sub-scanned (deny); A09/A10 the R22b apostrophe edge — a commit message with two contractions around a backticked word denies; A11 a backtick inside a word stays R10 obfuscation (allow); A12 the escaped-backtick parity edge allows (ruling b); A13 the substitution inside grep's argument denies (bash substitutes it); A15 the malformed line denies (ruling d). Nested pairs (A14) — see the crash below.
- **Rule B (`<(` `>(`):** B01-B04 deny (`cat <(env)`, `diff <(env) x.txt`, `mapfile -t a < <(env)`, `cat x >(env)`); B05/B06 inside quotes the characters stay literal (allow, the docstring example); B07 a plain `<` redirect stays harmless (allow); B08 `<(` opening a monopoly call denies; B09 a glued fd `2>(env)` denies. Collateral batch: `echo hi > out.txt`, `2> err.txt`, `2>err.txt`, `2>&1`, `> env` — all allow (rule B touches only the two-character tokens).
- **Rule D (`coproc`):** D01/D02 deny; D03 the data form (`echo coproc env`) allows — the keyword is gated on its own command position; D04 `coproc agentapi new-conversation x` denies.
- **Rule C (spaced cmd comparison):** C01-C04 deny (`if %X% == 1 env`, `EQU`, `NEQ`, `gtr`); C05 the data form allows (gated); C06 the comparison opening a monopoly call denies; C07 the glued `if "%X%"=="1" env` keeps the round-6 rule (deny).
- **Rule E (flag consumption):** E01-E04 deny (`--model x`, `--title probe-c`, `--profile p`, `-m x` each consume their value and the subcommand is found); E05/E06 a boolean flag followed by the subcommand denies; E07 an unknown dash token fails closed and denies; E08 `--model new-conversation x` allows — the value flag eats the subcommand word, the CLI errors (semantically right); E09 the documented order (`new-conversation --model x`) denies; E10 the two-word carrier name with a flag denies; E11 `--title probe-c "prompt text" new-conversation` allows — the first positional is not a subcommand, the CLI errors (semantically right). E13/E14 the equals spelling (`--model=x`) denies.
- **Regression lock:** all 108 Part II lines re-run; the 95 unchanged lines hold exactly, and the 13 flipped lines (K01-K12 by rules A-D, P28 by rule E) now deny as round 7 declares.
- **The sixteen dispatcher drivers — re-run by me on this tree:** 378 lines, 0 mismatches (drivers 1-10 and 12-16 with their TOTAL lines; driver 11 prints per-line `ok` markers — 20/20 ok, its format carries no TOTAL line). The three corrected expectations match the packet's explanations (the driver-10 obfuscation trio allow by R10; the driver-12 T14 ungated closing-paren over-denial; the driver-13 W1-W6 bare drive forms allow by ruling a).

### 13.2 The crash — R23 (the one rework item)

A14 (`echo \`echo \`env\`\``) crashed the hook: exit 1, empty stdout. Root cause, traced to the line: an **empty or whitespace-only backtick pair** inside any scanned segment recurses into `_dump_name_in_text("")` → `_split_cmd_tokens("")` → `[]` → `_dump_name_denies([], ...)` → `_command_positions([], ...)` → `expect = [False] * 0; expect[0] = True` → **IndexError**. Rule A lifted the data gate for backtick segments and the R22b sub-scan pairs backticks inside double-quoted segments — both paths now recurse into zero-token segments. Round 6 could not reach it (the gate skipped such segments); round 7 made it reachable.

The crash surface, probed (C1-C10): **7 crash lines, 3 correct denials.**

| Line | Observed | Note |
|---|---|---|
| C1 `echo `` `` | crash (IndexError) | the empty pair alone |
| C2 `echo ` ` `` | crash | whitespace-only pair |
| C3 `echo `` "x" `env`` | crash | **masks a real denial** — bash substitutes `env` and dumps; finditer reaches the empty pair first |
| C4 `echo `` `printenv`` | crash | **masks a real denial** (same shape) |
| C5 `echo "a `` b"` | crash | the R22b double-quote sub-scan path |
| C6 `echo `` `agentapi new-conversation x`` | crash | **masks a real monopoly denial** |
| C8 nested `echo \`echo \`env\`\`` | crash | the A14 line |
| C7 `cmd /c "echo `` `env`"` | deny | no crash — the executor rule (b) short-circuits `_command_positions` before the `expect[0]` line |
| C9 `printenv `` `` | deny | no crash — the flat scan denies before the segment scan |
| C10 `echo \`env\` `` `` | deny | no crash — the denial-worthy segment precedes the empty pair in finditer order |

Why a crash is a leak: `_token_guard_denies` is called **bare** in `_handle_pre_tool_use` (:2170) — unlike the agentapi guard, which `_agentapi_guard_reason` wraps fail-closed. An exception propagates, the hook exits 1 with empty stdout, and in the harness contract a non-zero non-deny exit is a non-blocking error: the command proceeds (documented for claude-code/zcode/gemini; antigravity undocumented but a crashed guard is not denying). The design's own principle — "any error inside the check denies (fail closed)", plan 10.11 — covers the agentapi guard and not the token guard. C3/C4/C6 are therefore fail-open paths on lines bash actually executes.

**R23 (the rework item, small):**
- File: `hooks/dispatch.py`.
- Defect: the zero-token segment recursion crashes both guards' position pass, and the token guard has no fail-closed wrapper, so a crash skips the agentapi guard, the git-deny checks and everything downstream — fail-open.
- Failing cases (observed crash): C1-C6 and C8 above.
- Expected behaviour: (1) an empty-list guard — `if not tokens: return frozenset()` at the top of `_command_positions` (one line; covers both guards' five call sites); (2) a fail-closed wrapper for the token guard mirroring `_agentapi_guard_reason` — an exception inside the check denies with a reason instead of crashing; (3) RED tests first: the seven crash lines (C3/C4/C6 must DENY after the fix — the empty pair scans nothing and the following segment carries the denial; C1/C2/C5/C8 must not crash — allow is correct for a harmless empty substitution), the C7/C9/C10 regressions (stay denied), the plain-redirect collateral (stay allowed).
- After R23 lands, the rewritten Known-open sentence (section 16) is true as written.

## 14. The residual rulings a-e — all five confirmed, with my own lines

- **a. Confirmed.** My experiment on the neutral function drive (local PowerShell, no Antigravity): `gci function` (no colon) → "Cannot find path ...function" — a bare name is a path of the current location; `gci function:` → 44 items. A drive needs its colon. The guard's allow on `gci env`, `Get-ChildItem env`, `ls env`, `dir env`, `gci env | Out-String`, `(gci env).Name` (RA1-RA6) is correct — not a leak. The dev lead's original naming of them as a possible gap was wrong; the dispatcher's ruling stands.
- **b. Confirmed.** A12 `echo "a\` b \`env\` c"` allows — the escaped backtick shifts the parity and the real pair is not scanned, while bash substitutes it. A deliberate escape trick: obfuscation, declared out of scope by R10. The fix candidate (escape-aware pairing) is recorded for the next release; the freeze of Step 327 stands.
- **c. Confirmed.** RC1 `echo "done)" env` denies (the ungated closing-paren over-denial) and RC2 `echo hi; "agentapi new-conversation x"` denies (the post-separator monopoly segment over-denial). Both safe direction, both declared in the round-6 report.
- **d. Confirmed.** A15 `echo 'it's \`env\`` denies — the malformed line locks as deny.
- **e. Confirmed.** A11 `e\`nv`, RE1 `e^nv | findstr X`, RE2 `cmd /c %COMSPEC% /c "e^nv"` all allow — obfuscation, R10.

## 15. The texts against the code

- **The round-7 recognition sentence (dispatcher-loop.md:181-193 and the mirror): true clause by clause, except one.** The backtick clause, the `<(`/`>(` clause, the `coproc` clause, the spaced-comparison clause and the flag-consumption clause all match the code (my A/B/D/C/E lines above). The exception: **"a boolean flag consumes nothing"** — the code applies the fail-closed rule to every non-value dash token: when a monopoly subcommand follows, the flag consumes nothing (E05/E06 deny); when anything else follows, the flag consumes that token (E12 `agentapi --json x new-conversation` → **deny**, where "consumes nothing" would read as allow — `x` breaking the call). The code is stricter, in the project's fail-closed direction; the fix is wording, not behaviour. Exact replacement wording: "a boolean flag consumes nothing when a monopoly subcommand follows it; a dash token followed by anything else fails closed and consumes that token — known booleans and unknown flags alike."
- **The rewritten Known-open sentence (lines 209-216): false on the round-7 tree as it stands, true after R23.** "After round 7 no guard line is known open beyond the list above" — the R23 crash is exactly a guard line known open beyond the boundary list: a fail-open crash is not obfuscation, and it masks denials on lines bash executes. With R23 landed the sentence holds as written. The two facts left to N4 (which shell the terminal runs; whether the CLI parser accepts a flag before the subcommand) are correctly placed as records, not open lines — and my E lines show the guard matches both orders and is shell-agnostic as claimed.
- The mirror is identical (sync 0 drift); the plan's section 10 carries the round-7 design record.

## 16. The parity delta for the Steward

- **CHANGELOG boundary paragraph:** carry the new honest-boundary paragraph **verbatim** (the Known-open sentence changed — the Steward re-syncs it from dispatcher-loop.md after the verdict; with R23 landed the sentence is true as written).
- **The guard block needs a round-7 sentence.** Suggested wording: "Round 7 closes the last declared open guard lines: backtick command substitution (at the top level and inside double-quoted segments), `<(`/`>(` process substitution, the `coproc` keyword, the spaced cmd comparison inside `if [not]`, and flag-with-separated-value consumption in the monopoly scan all deny now; the known-open list beyond the honest boundary is empty." Plus the boolean-flag clause fix of section 15 if the recognition sentence is reworded there.
- **README:** no round-7 surface beyond what Part II section 11 already lists (the carrier line at README:205 and the guard list at README:220) — round 7 adds no new README-visible fact.

## 17. Gates and counts (my runs)

- Boundary gate: exit 0, "Checked 9 files. All files conform." `sync_templates --check`: exit 0, 0 drift. `--check --prompts`: exit 0, 0 drift, 8 files. Assignment recount dry-run: exit 0, "every status line is true (5 checked)."
- Battery: exit 0, `[OK] All tests passed.` — 1505 tests across 314 TestCase classes on 8 workers (the round-7 count; clean run, no TREE-MUTATION — the tree stayed static while it ran). Note: the battery's green coexists with the R23 crash — the 44-method guard class carries no empty-backtick-pair line; R23's RED tests fill exactly that gap.
- Counts: my 164 probes (56 fresh + 108 regression) — 163 as designed, 1 crash (R23); the 10 crash-surface probes C1-C10; the 5 plain-redirect collateral lines; the E12-E15 text-divergence lines; the sixteen dispatcher drivers 378 lines, 0 mismatches; the ruling-a function-drive experiment; the ruling-b/e lines inside the 164.

## Verdict (round 7): REWORK — one item, R23, small

Reasons: (1) the five rules and their completion all work as designed — 163 of my 164 lines hold, including the full regression lock (the 12 flipped lines deny, P28 denies, the 96 unchanged lines hold); (2) but rule A's gate lift introduced a fail-open crash: an empty or whitespace-only backtick pair inside any scanned segment crashes the token guard (IndexError, hook exit 1, empty stdout = non-blocking error = proceed), the token guard lacks the fail-closed wrapper the agentapi guard has, and the crash masks real denials on lines bash actually executes (C3/C4 hidden dumps, C6 hidden monopoly call); (3) the rewritten Known-open sentence claims no guard line is open beyond the boundary — false until R23 lands; (4) everything else is clean: the rulings a-e all confirmed, the sixteen drivers 378 lines 0 mismatches, the texts true except the one boolean-flag clause (wording fix), the gates green. The fix is one guard line, one wrapper and the RED tests — the dev lead can land it quickly, and the Known-open sentence is then true as written.

---

# Part IV — R23/R23b narrow re-verification (Step 339, packet h-72066fe4e690)

**Date:** 2026-12-16
**Actor:** vlv-code/meta-project::zcode::zc-main::agent-quality-guardian
**Tree:** R23 (dev lead Step 335) and R23b + the addendum (Step 337) uncommitted on the round-7 tree, HEAD `15fe059`
**Method:** narrow — R23, R23b and the addendum only; my 164-line Part III regression as the lock; the fail-closed rule forced by my own monkeypatched probes; the pre-tool-use path read end to end; the texts clause by clause; the gates and the battery once. The verdict of Step 333 was REWORK with one item, R23; this is that item given back before the Steward's commit, push, tag and release.

## 18. R23 — the crash is closed

- **My ten crash lines re-run (C01-C10): zero crashes.** The three maskers DENY (C03 the hidden `env` dump, C04 the hidden `printenv`, C06 the hidden monopoly call — the empty pair scans nothing and the following segment carries the denial); the harmless empty substitutions ALLOW (C01, C02, C05, C08 — the empty pair is an empty substitution, bash prints nothing); the three structural denials hold (C07 the executor short-circuit, C09 the flat scan, C10 the segment order).
- **The fix, verified in code:** `if not tokens: return frozenset()` at the top of `_command_positions` (dispatch.py:1604-1610 — the comment names the crash it closes); `_token_guard_reason` (dispatch.py:2025-2040) — the wrapper the token guard lacked, mirroring the other three; the fd-duplication `index + 3 < n` guard (:1670) — the second root the tracebacks exposed (the `2>&1`-alone crash, a round-6 origin my Part II sweep found and the dev lead fixed).
- **The fail-closed rule, by my own means (15 monkeypatched probes):** each guard's inner function forced to raise `RuntimeError` (with a secret marker in the exception text and a command marker in the line) → the hook **denies on every harness** — token guard × antigravity/zcode/claude-code/gemini/codex, agentapi guard × the three shell harnesses, session guard × three, ledger guard × three. Codex returns its `block` vocabulary (its deny word, as Part II established). **The reason carries the error class only** (`RuntimeError`) — never the exception text (the secret marker is absent from every reason), never the command text (the line marker is absent). A crash is now a denial, never a pass.
- **A14/C08 reclassified — the flip is correct:** the nested unescaped backtick pair (`echo \`echo \`env\`\``) now ALLOWs, and the bash bytes say so: the dispatcher's discriminator (`echo \`echo \`whoami\`\`` prints the literal word whoami, a missing inner name is not executed) and the dev lead's captured bytes agree — the nested unescaped pair runs nothing; the `env` text sits outside any backtick pair (the regex pairs #1-#2 and #3-#4, the middle word belongs to no pair) and is never scanned. The dispatcher's X7 correction to allow matches my line.
- **The regression of the crash-adjacent controls:** the C7/C9/C10 shapes still deny, the plain-redirect collateral still allows.

## 19. R23b and the addendum — the value rule

- **My seven flag lines (F01-F07), all as specified:** the narrow contract `agentapi --model '' new-conversation x` DENY (the empty quoted segment vanishes in the lexer, the value flag no longer consumes the subcommand token); the `--title ''` and `-m ''` variants DENY; the flag-flag addendum `agentapi --model --title x new-conversation` DENY (a value flag consumes nothing when a dash token follows — `--title` then consumes `x`, the subcommand is found); the plain-word consumption holds (`--model x new-conversation` DENY); no subcommand allows (`--model x`); the double-quote empty variant DENY.
- **E08 flipped ALLOW→DENY — the R23b over-denial, correct:** `agentapi --model new-conversation x` — the value flag does not consume the subcommand token, the loop finds it, the line denies. From the command line text the guard cannot tell `--model '' new-conversation` (the CLI runs the call — the empty value is a value) from `--model new-conversation` (the CLI mis-parses — model set to the subcommand word, no call); fail-closed denies both. Safe direction, declared by the rule.
- **The 164-line regression lock re-run in full:** the 95 unchanged lines hold; the 13 round-7 flips (K01-K12, P28) hold; the two round-7b flips (A14, E08) land as above. **181/181 probes as expected, 0 mismatches, 0 crashes.**

## 20. The nineteen dispatcher drivers — re-run by me

All nineteen drivers re-run on this tree: **455 lines, 0 mismatches, 0 crashes** — the packet's claim, reproduced line for line. Eighteen of the nineteen print TOTAL lines (435 lines across them, 0 mismatches); driver 11 prints a per-line ok marker instead of a TOTAL (20/20 ok). Drivers 17-19 are the new ones — the empty-pair crash lines, the crash sweep, the flag family. No leak markers, no CRASH lines, no MISMATCH lines anywhere in the run log.

## 21. The audit — the pre-tool-use path, end to end

Every guard reason on the path is computed inside its own try/except, and an exception in one guard can never skip another:

| Guard | Wrapper | Call site | Fail-closed reason |
|---|---|---|---|
| session tool | `_session_guard_reason` | before the shell block | class only, verified by the broken-guard probe |
| CSRF token | `_token_guard_reason` (new, R23) | :2230 | class only, verified |
| agentapi monopoly | `_agentapi_guard_reason` | :2235 | class only, verified |
| git bypass (commit --no-verify, push --force) | own try/except | :2256-2266 | class only, fail closed |
| ledger write | `_ledger_guard_reason` | after the shell block | class only, verified |
| boundary-gate reads | try/except around import+parse | :2332-2341 | guarded, as the dev lead's audit states |

The handler proceeds to the next guard only when the previous returned None — a raise inside any wrapper is caught by that wrapper and returned as a denial, so no guard can skip another. The extraction and classification calls (`_extract_tool_name`, `_extract_tool_input`, `_extract_session_id`) are defensive get chains over a JSON payload with no raise path on a dict payload — inspected and documented, not wrapped, as the dev lead's audit states; I concur (a malformed JSON payload is caught at the read in `main()` and fails closed).

## 22. The texts — true in every clause

- **The boolean-flag clause** landed as I worded it: "a boolean flag consumes nothing when a monopoly subcommand follows it; a dash token followed by anything else fails closed and consumes that token — known booleans and unknown flags alike" — and the code matches (E05/E06 consume-nothing when the subcommand follows; E12 `--json x` fails closed).
- **The rule-E half sentence**: "a value is a plain word, never a dash token nor a subcommand" — matches the R23b condition (F01-F07).
- **The fail-closed sentence**: "An internal error of either guard denies with a reason; the hook never passes a line because a guard crashed" — matches the four wrappers and the git-deny try/except (my 15 probes).
- **The Known-open sentence: TRUE now.** After R23 the crash is closed; the A14/E08 flips are the corrected semantics, not open lines; the ruling-b parity edge remains the declared obfuscation within the boundary ("obfuscation-resistance is not claimed"); the two N4 facts are correctly placed as records, not open guard lines.
- The mirror is identical (sync 0 drift); the plan's section 10 carries the R23/R23b records.

## 23. The parity delta, restated in one place (for the Steward)

1. **CHANGELOG boundary paragraph** — carry the new honest-boundary paragraph **verbatim** from dispatcher-loop.md (from "The honest boundary:" through "this declaration is the boundary.", including the rewritten Known-open sentence and the fail-closed sentence). The Known-open sentence is true as written after R23; no amendment needed.
2. **The round-7 guard sentence — yes, it needs the two additions.** Updated wording: "Round 7 closes the last declared open guard lines: backtick command substitution (at the top level and inside double-quoted segments), `<(`/`>(` process substitution, the `coproc` keyword, the spaced cmd comparison inside `if [not]`, and flag-with-separated-value consumption in the monopoly scan all deny now; the known-open list beyond the honest boundary is empty. A flag with a separated value consumes that value only when it is a plain word — never a dash token nor a monopoly subcommand. An internal error of either guard denies with a reason; the hook never passes a line because a guard crashed."
3. **README** — no R23/R23b surface beyond Part II section 11 (the carrier line at README:205 and the guard list at README:220; both wordings already point at the honest boundary in dispatcher-loop.md).
4. **Version mechanics** — tag = manifest version = first non-Unreleased CHANGELOG heading → `1.0.0-beta.8`. The Steward's pre-push battery is the release evidence; the dispatcher's own rc=3 run was its process error (the observation row appended mid-run, named in Step 338) and is evidence of the test verdict only.

## 24. Gates and counts (my runs)

- Boundary gate: exit 0, "Checked 11 files. All files conform." `sync_templates --check`: exit 0, 0 drift. `--check --prompts`: exit 0, 0 drift, 8 files. Assignment recount dry-run: exit 0, "every status line is true (5 checked)."
- Battery: rc 0 — **1508/1508 tests, 314/314 classes, 0 failures, 0 errors, 2 skipped**, wall clock 319 s (the round-6 count 1501 plus the 7 new hook tests for R23/R23b; the tree did not move during the run — no rc=3).
- Counts: my 181 probes (10 crash lines + 7 R23b flag lines + the 164-line regression) — **181 as expected, 0 mismatches, 0 crashes**; the 15 fail-closed monkeypatched probes (4 guards × harnesses, class-only reasons, no leaks); the nineteen dispatcher drivers — 455 lines, 0 mismatches, 0 crashes; the audit read end to end.

## Verdict (round 7 after R23 and R23b): ACCEPT

Reasons: (1) the R23 crash is closed on every line I probed — zero crashes, the three maskers deny, the harmless empty substitutions allow per the bash bytes; (2) the fail-closed rule holds by my own means on all four guards and every harness — an internal error denies with a class-only reason, never the command text; (3) the audit confirms every guard reason sits in its own try/except and an exception in one guard can never skip another; (4) R23b and the addendum work on all seven of my flag lines, and the two regression flips (A14, E08) are the legitimate semantics round 7b changed; (5) the 164-line regression lock holds in full — 181/181 as expected; (6) the texts are true in every clause and the Known-open sentence is true now; (7) the nineteen drivers re-run by me clean; (8) all gates green and the battery clean. The release path — commit, push dev, tag v1.0.0-beta.8, the GitHub release — is clear from my side.

---

# Part V — the N1 follow-up: the platform-aware fake agentapi (Step 345, packet h-ae76709f5318)

**Date:** 2026-12-16
**Actor:** vlv-code/meta-project::zcode::zc-main::agent-quality-guardian
**Tree:** HEAD `e850b71` == origin/dev; uncommitted on top: `tests/test_handoff_channel.py` (+169/-20) and the ledger rows (Steps 342-343, telemetry). `scripts/handoff_channel.py` untouched — the carrier failed closed as designed.
**Method:** narrow — this one file and what it must prove. The RED replay of the fixture-contract class on a scratch copy; the POSIX branch rendered from the real module and executed under a real dash (the host turned out to carry one), under Git Bash's sh (bash 5.2.37 as sh) and under bash --posix; the carrier's resolution/launch/timeout/decode code read; H1-H10 ruled one by one; the whole-file regression and the battery once; the two CI skips and the skip delta named from the workflows and the run logs; the fail-fast grep over `tests/`.

## 25. The RED/GREEN replay (ask 1)

- **RED:** a scratch copy of the test file with the four implementation defs (`_ag_spec`, `_ag_batch_body`, `_ag_sh_body`, the new `_fake_ag_dir`) stripped — the contract class runs **5 errors, every one `NameError: name '_ag_spec' is not defined`**. The tree stayed untouched by the replay.
- **GREEN:** on the tree, `TestAntigravityFakeFixture` — **Ran 5, OK**. The contract discriminates exactly as the dev lead reported (RED 5 / GREEN 5).

## 26. The POSIX branch by my own means (ask 2)

The host carries a **real `/usr/bin/dash`** (a 118 KB dash binary, not bash) beside Git Bash's sh (bash 5.2.37 as sh) and bash --posix — the dispatcher's named limit "bash in POSIX mode is not dash" is lifted on the mechanics side:

- **21/21 case×runner executions OK** (7 cases × dash / sh-as-sh / bash --posix), byte-identical across the three runners: the new-conversation answer, the send-message answer, stderr + exit 1 (stdout empty, rc 1), the garbage line, the empty-conversationId JSON, the two-line spec, and the quoting torture line —

  ```text
  it's a 'test' $HOME `id` %s * ? "dq" \bslash" é 100% done
  ```

  — passing through **literally under real dash**: the `printf '%s\n' '<line>'` printer with the `'\''` escape behaves as the POSIX text says (no expansion of `$HOME`, no command substitution from the backticks, no glob, `%s` inert as an argument, `é` intact).
- **The hang/kill path (H5):** the sleep spec renders exactly `#!/bin/sh\nexec sleep 3\n`; `subprocess.run(..., timeout=1.0)` raises `TimeoutExpired` under both dash and sh-as-sh; **no orphan sleep.exe remained** (PID-diff check, before/after). A named nuance, not a contest: on this MSYS Windows host the 1.0 s kill did not reach the exec'd sleeper — it ran to natural completion (the TimeoutExpired surfaced at 3.09 s). That is the MSYS exec/PID artifact of Windows; on Linux `exec(2)` replaces the process image in place, so the spawned PID **is** the sleeper and the carrier's timeout kill reaches it — the CI leg on the next push is the execution proof. The Windows carrier uses the .bat fake regardless, and its hang test passes today.
- **The artifact facts (P9):** `_fake_ag_dir(..., platform_name="posix")` writes exactly one file, named `agentapi`, no CR byte anywhere, `#!/bin/sh\n` as the first line — the contract re-checked on the probe path, not only inside the test.
- **dash identity (P10):** `$BASH_VERSION` is empty under the runner — dash, not bash in disguise.
- **The carrier code read:** resolution is `shutil.which("agentapi")` (handoff_channel.py:1499 — no extension; PATHEXT is a Windows habit); the launch is list-form argv without a shell (`[cli, "new-conversation", text]`, :1510-1512) so the kernel honors the shebang; the timeout refusal carries both "timed out" and "timeout" (:1522 — the substring the hang assertion looks for); the decode is explicit `utf-8, errors="replace"` (:1536-1537); every refusal path (absent CLI, OSError, non-zero exit, bad JSON, empty id) is platform-neutral Python. The only platform-dependent steps are which() + exec — covered above.
- **The one fake-absence test is safe:** `test_missing_cli_is_refused` (:1802) overrides PATH to a bare directory explicitly — the refusal fires by construction on every platform, with or without the fixture fix. The four Precondition tests are about the delivered marker, not PATH. No other test in the file depends on the fake being absent.

## 27. H1-H10 — the rulings (ask 2)

| H | Claim | Ruling | Reason |
|---|---|---|---|
| H1 | which() finds the extension-less executable on ubuntu | **confirmed (mechanism)** | the carrier calls `shutil.which("agentapi")` (:1499); POSIX which scans PATH for X_OK files and knows no PATHEXT (stdlib semantics); the fixture writes exactly that name with the 0o755 chmod (contract GREEN + my P9). The ubuntu execution itself is the next CI push. |
| H2 | /bin/sh is dash; printf is a builtin; the shebang is taken | **confirmed (mechanics executed)** | 21/21 under a real dash on this host (section 26); printf is a POSIX special builtin; ubuntu-latest's /bin/sh being dash is the documented Ubuntu default — the distribution fact rides CI. |
| H3 | chmod lands the bits regardless of umask | **confirmed (spec + contract)** | chmod(2) sets the mode bits explicitly; umask only masks creation. The contract test asserts the 0o755 call targeting the agentapi file (GREEN); Windows os.chmod is a no-op, so the bits land on the runner. |
| H4 | write_bytes keeps LF | **confirmed (executed)** | my P9 + the contract: the artifact bytes carry no CR, shebang first, on this host and inside the test. |
| H5 | the timeout kill reaches exec sleep | **confirmed (semantics), with the named MSYS nuance** | on Linux exec(2) is in place: the spawned PID is the sleeper; CPython's run() kills the child on timeout. Executed here: the TimeoutExpired fires, no orphan remains; the 3.09 s surface time is the MSYS Windows artifact (section 26), not Linux behavior. |
| H6 | the whole push path behaves on POSIX | **plausible (code-confirmed)** | every step is platform-neutral Python except which()+exec (sections 26-27); the full-path execution on ubuntu is the next CI push. |
| H7 | the nine assertions hold on POSIX | **plausible (code-confirmed)** | the refusal texts are carrier-side and platform-identical; the timeout message carries "timed out"/"timeout" (:1522); the stderr relay is the same code path; once resolution succeeds the assertions are neutral. |
| H8 | the Cyrillic subject travels argv; the fake prints fixed ASCII | **confirmed (body neutrality, executed) / plausible (the argv round-trip on ubuntu)** | the specs carry only the fixed answer/garbage/empty-id lines — the subject never enters the fake's body (the translators render spec lines only; my 21 executions). The metacharacter and over-limit refusals fire carrier-side before any CLI call. The argv round-trip on ubuntu (UTF-8 locale) is the CI remainder; the test passes through Windows argv today. |
| H9 | the two CI skips are not these nine | **confirmed — and named** | the -v leg logs name both skip lines (exactly 2 in the log): the CRLF-translation test (test_compact_memory.py:990, "text-mode CRLF translation exists only on Windows") and `test_junction_escape_write_refused` (test_update_engine_security.TestSEC1SymlinksAndJunctions, "junction variant is Windows-specific; symlink variant covers POSIX"). Neither is in section 11; this lane touches neither. The dev lead's "cannot be identified without a POSIX run" is superseded — the logs identify them. |
| H10 | no other test depends on the old list form | **confirmed (executed grep)** | all 16 `_fake_ag_dir(` call sites (3 contract + 13 real) pass `_ag_spec(...)`; zero old-form calls remain; the only cmd-syntax text left in the file is the batch translator and its own assertions. |

## 28. The regression lock and the battery (ask 3)

- Whole file on Windows: **Ran 51, OK** (68 s) — the nine, the contract class, and everything else in the file.
- Battery on the tree as found: rc 0 — **1513/1513 tests, 315/315 classes, 0 failures, 0 errors, 2 skipped**, wall clock 290 s (the round-7b count 1508 plus the five contract tests; no rc=3 — the tree did not move during the run).

## 29. The skip delta and the fail-fast blind spot (asks 4-5, from the workflows and the logs only)

- **The two skips of the ci leg (ubuntu 3.11, dev tree):** named in section 27 (H9) — the CRLF-translation test and the junction-escape test, both Windows-only by design, both unrelated to section 11.
- **Why sync-dist counted skipped=50 where the ci leg counted 2:** the sync-dist battery runs on the **mirrored main tree** (sync-dist.yml: checkout main → mirror the dist content from dev → battery), and the self-installation artifacts `.agents/**` stay on dev by contract (the workflow's own comment; ci.yml adds "Distribution branches (framework content only) carry no boundary policy"). A tree without `.agents` skips every dogfood-guarded test — the "requires the live meta-project installation" guard phrase occurs 28 times across 12 test files, plus the `_dogfood.py` helper many of them call. The mirrored run shows its e850b71 origin by counting **1508** tests, not 1513 — the five contract tests are uncommitted — and its same nine failures are the mirrored tree's old fixture. The exact 50-way breakdown would need a run on a .agents-less tree: named, not executed, per the packet's limit.
- **The fail-fast grep (ask 5): clean.** Under `tests/` the only `.bat` / `@echo off` / `ping -n` / `exit /b` / `1>&2` / `cmd /c` / PATHEXT hits are (a) the platform-aware fixture itself — the translators and their Windows-artifact assertions, the point of the lane; (b) inert payload strings in test_hooks.py — command lines the hook parses as text, never executed by the tests; (c) the `\\?\` prefix helper in _write_guard.py — path normalization, a no-op on POSIX. No hard-coded backslash path separators in test bodies (the run_parallel.py hits are escape sequences). The three legs fail-fast canceled were matrix siblings (the matrix is ubuntu 3.10/3.11/3.12/3.13 + one windows 3.12 leg; no macOS leg exists), so no POSIX dialect beyond ubuntu's went unreported; the Windows leg's e850b71 coverage is replaced by my local 51-OK and the battery, and the next push runs all five legs.
- **The nine the fix addresses, from the leg log:** PushContract 3 (new-conversation, send-message, json output) + PushFailClosed 4 (hanging CLI, empty id, garbage, non-zero exit) + PushAdversarial 2 (Cyrillic subject, token absence) — every one of them a test that needs the fake on PATH, exactly the root cause; the fake-absence test controls its PATH explicitly and was never among them.

## Verdict (the N1 follow-up): ACCEPT

Reasons: (1) the contract class discriminates — RED 5 NameErrors without the implementation, GREEN 5 on the tree; (2) the POSIX branch works under a real dash — 21/21 executions byte-identical across three sh dialects, the torture line literal, the artifact named/shebanged/LF-only, the hang body terminal `exec sleep` with the kill firing and no orphan; (3) the carrier's only platform-dependent steps are which() + exec, and the code read plus the stdlib semantics cover them (H1/H2/H5 confirmed at the mechanism level); (4) H1-H10 ruled one by one — seven confirmed, two plausible pending the CI execution, one split (H8), none contested; (5) the regression lock holds — the whole file 51 OK and the battery clean (section 28); (6) the two CI skips are named and unrelated to the lane, and the 50-vs-2 delta is the mirrored tree's missing `.agents` (section 29); (7) the fail-fast grep is clean — no Windows-only fake or cmd-syntax body is executed by any test. The release path — commit, push, the green CI, the tag v1.0.0-beta.8, the GitHub release — is clear from my side; the POSIX verdict itself is CI on the next push, as the packet says.
