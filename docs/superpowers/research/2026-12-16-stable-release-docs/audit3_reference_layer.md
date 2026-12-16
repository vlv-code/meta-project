# Audit 3 — Reference Layer (skills, templates, hooks, public command surface)

Repo: `C:/Users/adm_zhuravlev/Documents/antigravity/meta-project`, branch `dev`, HEAD `541ba05`. Read-only audit, 2026-12-16.
Read-only gates re-run during the audit: `python scripts/sync_templates.py --check` → "0 drift"; `--check --prompts` → "0 drift … 8 file(s)". All 13 public scripts' `--help` captured and cross-checked; every command shown in AGENTS.md / README.md / skills was flag-checked against the real argparse definitions.

## Summary

| Area | WRONG | STALE | MISSING | INCONSISTENT |
|---|---|---|---|---|
| Skills (12 SKILL.md + 7 references) | 0 | 2 | 0 | 2 |
| Templates | 0 | 2 | 1 | 3 |
| Hooks (hooks.json + dispatch.py + docs) | 0 | 0 | 2 | 1 (UNVERIFIED) |
| Public command reference | 0 | 0 | 5 | 0 |
| relay-handoff references (not in flux) | 0 | 1 | 1 | 0 |
| **Total** | **0** | **5** | **9** | **6** |

No broken relative markdown links anywhere in skills/ or templates/ (all link targets exist). No documented flag was found to be missing from any `--help`; no wrong script names in any documented command. `record_step.py` commands in AGENTS.md §5, all triage verbs/flags, all `handoff_channel.py` flags quoted by the relay skill, the relay banner text (SKILL line 147 vs `hooks/dispatch.py:398`), packet id format `h-`+12 hex (`token_hex(6)`, handoff_channel.py:920), exit-2 refusal contract (handoff_channel.py:36-38), and the cache-path claim in the update skill (`_update_bundle.py:343-356`) all verify clean.

## 1. Skills

SKILL.md line counts (manage budget 240): decommission 109, ground 97, init 157, **manage 234 (≤ 240 — 6 lines of headroom)**, record-observation 69, relaunch-team 61, relay-handoff 166, scan 126, sync-architecture 44, triage-incident 85, tune 102, update 130. Total 1380.

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| skills/scan-meta-project/SKILL.md:24 | STALE-med | "* Automatically invoked by `init-meta-project` at the conclusion of initialization." | `grep -i scan skills/init-meta-project/SKILL.md skills/init-meta-project/references/scenarios.md` finds no invocation of scan anywhere in init (only "Express Scan" as its own Pass-1 name). Init ends with "Recommended next step: Invoke 'manage-meta-project'". | Drop the bullet, or replace with: "* Run after `init-meta-project` when the user asks to verify the fresh scaffold." |
| skills/relay-handoff/SKILL.md:7-9 | STALE-med | frontmatter description: "instantly via a channel provider (Claude Code channel server) or native session tools (ZCode, orchestrator-hosted), otherwise at the next session start via the session-start hook banner." | The body (lines 57-61, 133-141) and README.md:205 add the third carrier: `antigravity-agentapi` via `push`. Description predates beta.8. | Append to description: "…or via the app's own `agentapi` CLI on an Antigravity `orchestrator-hosted` installation (the `push` helper), otherwise…". |
| skills/manage-meta-project/SKILL.md:176 | INCONSISTENT-low | "apply deconfliction delta via `scripts/manage_reports.py deconflict --apply`" | `deconflict --help`: `--installation` and `--new-role` are required; run as written the command fails. | Show the full form: "`python scripts/manage_reports.py deconflict --installation <id> --new-role <role_id> [--new-triggers ...] --apply`". |
| skills/init-meta-project/SKILL.md:100-101 | INCONSISTENT-low | Scenario 1 list: a bullet "- **Pass 1 (Express Scan):** …" is followed by an orphan numbered item "5. **Create initial knowledge slice drafts and registry:**" (no items 2-4) then "##### Pass 2". | Visual inspection of lines 99-110. | Renumber as sub-steps of Pass 1 (1. Express scan … 5. Slices and registry) so the fallback outline parses as a list. |

Verified OK: every SKILL.md drives the scripts it names with flags that exist (manage → manage_reports init/manage/latest/deconflict; init → inspect/manage_reports; update → update_meta_project check/plan/apply/restore + verify_identity; ground → verify_identity/triage check-tasks/record_step/inspect --facts-digest; triage → all six verbs with exact flags; record-observation → record_obs + compact_memory (16 canonical categories match `record_obs.py:29-46`); scan → check_boundaries --audit-tree + unittest discover; tune → inspect/verify_identity/check_boundaries; decommission & relaunch-team commands match handoff_channel/manage_reports help — both files are in flux, not judged). Progressive disclosure: the intentional SKILL↔reference duplication (init fallback outline vs scenarios.md; manage vs competencies.md) is currently contradiction-free. When-to-invoke phrases in all 12 skills cover the plausible user wordings (incl. Russian triggers in update/scan/tune/triage/relay/relaunch/decommission); the weakest set is sync-architecture ("update architecture", "sync component map", "extract architectural foundations") — a user saying "refresh the component map" would still need the word "architecture". Minor, noted, no change required.

## 2. Templates

Canonical roles: `templates/AGENTS.md` is the canonical scaffold (placeholders; synced byte-identical into `skills/init-meta-project/resources/AGENTS.md`, sync check = 0 drift); root `AGENTS.md` is the framework's own filled instance. Sections 3, 4, 5, 6, 8 are textually identical between the two except where noted; §2 is intentionally generic in the template; §7 differs in wording only (template: "using `scripts/verify_identity.py`", root:138: "verifies integrity via `scripts/verify_identity.py --check`" — align the template to root's `--check` for consistency, low).

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| templates/AGENTS.md:57 (also skills/init-meta-project/resources/AGENTS.md:57 and root AGENTS.md:59) | STALE-med | relay-handoff registry line: "— instantly on a harness with a channel (Claude Code) or with native session tools (ZCode, `orchestrator-hosted`), at the next session start elsewhere." | README.md:205 names the third carrier: "or via the app's own `agentapi` CLI on an Antigravity `orchestrator-hosted` installation (the `push` helper)". The relay SKILL body implements it. Fix in templates/ and propagate via `sync_templates.py --write`. | "— OPTIONAL (scenario `handoff_relay: enabled`): delivers a structured Handoff Packet into another role's session — instantly on a harness with a channel (Claude Code), with native session tools (ZCode, `orchestrator-hosted`), or via the app's own `agentapi` CLI (Antigravity, `orchestrator-hosted`), at the next session start elsewhere." |
| templates/reports/manage_report.json (whole file) | STALE-med | The canonical manage-report schema example carries neither `changes[]` nor a `launch` section nor any orchestration/model keys. | Top-level keys: `actor_id, bindings, checks, created_at, effective_capabilities, git_state, harness_id, init_run_id, input_fingerprints, installation_id, project_id, remaining_manual_actions, report_type, roles, run_id, scenario, schema_version, status`. The engine reads `changes` (manage_reports.py:692,729) and validates `launch` (_report_models.py:508 `validate_launch_section`); manage SKILL Phase 0.5 (lines 56-61) requires `changes[]`, Phase 5 (175) requires `set_orchestration` in `changes[]`, Phase 5 step 8 (190) requires the `launch` section; relaunch-team Phase 0/4 depends on `launch.roles`/`launch.models`. | Add to the template example: `"changes": []` plus one `{"kind": "set_orchestration", "installation": "ag-main"}` sample, and a `"launch": {"binding": "orchestrator-hosted", "interaction_mode": "route", "roles": [{"role": "…", "session_id": "…"}], "models": {"…": "…"}}` block, so the shipped example schema matches what the engine and skills actually read and write. |
| AGENTS.md:20 (root only; template §2 is generic) | INCONSISTENT-med | "- Core Code & Skills: `skills/` (init, manage, decommission, ground, scan, tune, update, record-observation, sync-architecture, triage-incident)" | The same passport's §4 (lines 57-58) registers `relay-handoff` and `relaunch-team`; §2 predates them. | Add both names to the §2 list: "…, `triage-incident`, `relay-handoff`, `relaunch-team`)." |
| AGENTS.md:24 | INCONSISTENT-med | "- Automation Scripts: … 12 scripts …" | `scripts/record_step.py` is absent from the §2 meta-map although §5 (lines 97-102) documents four of its command forms and the hook ledger guard calls it "the ledger tool". | Append "`, scripts/record_step.py`". |
| AGENTS.md:19-25 (§2) | MISSING-low | No meta-map line for the hooks layer. | README.md:218-222 documents `hooks/` (`install.py`, `dispatch.py`, `hooks/hooks.json`) and root `hooks.json` as first-class components; the passport meta-map omits them entirely. | Add: "- Harness Hooks: `hooks/` (`dispatch.py`, `install.py`, `hooks/hooks.json`), root `hooks.json` (Antigravity manifest) — see `hooks/README.md`." |
| templates/release_manifest.json:4-5 | note (release mechanics, not drift) | `"framework_version": "1.0.0-beta.8", "channel": "preview"` | Must be bumped at the 1.0.0 stable cut; `supported_registry_schemas` 1.0/1.1 already matches the engine. | Release step: set `1.0.0`, `channel: stable` (or the owner's chosen channel name). |

Verified OK: templates/project_knowledge/* carry the current rules — tasks.md has the Assignment/mode/status ledger rules and `close-probe` (lines 15-23, 48-54); boundaries.md has the `Red-Zone Policy:` header and `.agents/handoffs/**` Green entry (lines 5-6, 16); observations.md is the 5-column table the scan skill expects. templates/team/system_prompt.md rule 5 names both carriers (ZCode session tools + Antigravity `agentapi`) and the chain four-tool red line; rule 15 is the current mode-source rule; profile.md has the subagents rule. Nothing in templates contradicts the skills. templates/global/AGENTS.md is carrier-neutral and current.

## 3. Hooks (hooks.json → hooks/dispatch.py)

What each wired event does today (verified in dispatch.py):

- **SessionStart** (`hooks.json:3-8`; `hooks/hooks.json` SessionStart): read-only, ≤4000 chars (dispatch.py:289-518): repository state + facts digest (via `inspect_meta_project.inspect_repository` + `compute_facts_digest`); "Epistemic Alert: N open unverified item(s)" via `triage_incident.open_unverified_items` (452-462); "Memory Advisory" via `compact_memory` in-memory dry-run (470-493); "Post-Compaction Grounding" on a compact-sourced start (494-501); Antigravity identity injection "Meta-Project Identity: actor=… | role=…" or the "UNRESOLVED … fail closed" block (410-443); and the relay banner "Handoff relay: N packet(s) pending — <role> (<count>); read with: python scripts/handoff_channel.py list --role <your role>" (393-401).
- **PreToolUse**, in order (2179-2410): session-tool guard for recorded role chats (mode-aware route/chain red line, 2193-2200) → read tools always allowed, ADR #15 (2202-2208) → for `bash`/`run_command`-class tools: CSRF-token print guard (2230-2233; guards `ANTIGRAVITY_CSRF_TOKEN` disclosure, every conversation, dispatcher included, presence tests allowed) → agentapi monopoly guard (2235-2238; `new-conversation`/`send-message` denied in role chats under `route`, command-position matched, 2043+) → `META_PROJECT_ALLOW_RED_ZONE=1` override (2241) → git anti-bypass (`commit --no-verify`/`-n`, `push --force`/`-f`/`--force-with-lease`, 2255-2270) → for file tools: ledger write guard (2304-2309; `.agents/project_knowledge/tasks.md` written by `record_step.py` alone, any path spelling) → boundaries.md parse (fail-closed) → zone decision with precedence boundaries.md directive > CLI `--red-policy` > `ask` (2344-2348).
- **PostToolUse** (antigravity only, returns `{}`; records failures when `payload["error"]` truthy), **PostToolUseFailure** (claude/zcode, temp-dir sliding circuit breaker), **PreCompact** (probe/memory check), **PreInvocation** (delivers the queued one-shot circuit-breaker hint via `injectSteps`).
- Wiring: root `hooks.json` = Antigravity plugin-root manifest (`SessionStart`, `PreToolUse` edit matcher with `--red-policy ask`, `run_command` matcher, `PostToolUse`, `PreInvocation`) — every event is in dispatch.py's choices. `hooks/hooks.json` = Claude/ZCode plugin manifest (`SessionStart`, two PreToolUse matchers + the third `Session|Cron|DeferredToolCall` matcher for the session-tool guard, `PostToolUseFailure`, `PreCompact`). hooks/README.md documents the third matcher correctly (§3.8, line 49). Both manifests are consistent with the code.

| file:line | sev | what it says / gap | evidence | proposed fix |
|---|---|---|---|---|
| hooks/README.md:30-50 (§3) | MISSING-med | §3 documents the Bash anti-bypass guard, circuit breaker, pre-compact, session-tool guard and ledger guard — but NOT the CSRF-token print guard and NOT the agentapi monopoly guard. | `grep -i "csrf\|agentapi" hooks/README.md` → 0 hits; guards live at dispatch.py:2221-2238, 660-710, 1829-2178 and are announced in README.md:220 and CHANGELOG 1.0.0-beta.8. The draft below adds items 9-10. | Add drafted items 9-10 (below) to hooks/README.md §3. |
| hooks/README.md:16-27 (§2) + §3 | MISSING-med | The SessionStart prose never says the hook injects the role identity block (or the fail-closed UNRESOLVED block) in recorded Antigravity conversations, nor the relay pending banner. | dispatch.py:393-401 (banner), 410-443 (identity/UNRESOLVED). hooks/README.md §2 lists only injected-context field names per harness; §3.3 covers only Post-Compaction Grounding. | Add drafted item 11 (below). |
| hooks/README.md:21 vs :40 | INCONSISTENT-low (UNVERIFIED) | Matrix row: zcode config file ".claude/settings.json"; caveat 5: "A workspace hook in the `.zcode/config.json` of a project needs a one-time trust". | Both statements may be true simultaneously (schema-compatible settings file vs workspace trust store), but the README nowhere reconciles them. | One clarifying clause in the zcode matrix row: "workspace hooks may also be wired in `.zcode/config.json` (see caveat 5)". Marked UNVERIFIED — could not check a live ZCode Desktop from this audit. |

### Drafted "Hooks and guards" reference

Where it should live: **hooks/README.md, §3 "Security Boundaries & Important Caveats"** (it is already the canonical hooks surface linked from README.md:183 and README.ru.md:183; a separate docs/ file would create a second canonical place). The README.md hooks bullets already summarize the guards in one line and can stay as the pointer. Draft (short and honest):

```markdown
9. **CSRF-Token Print Guard (Antigravity; every conversation, dispatcher included).**
   On every `pre-tool-use` shell line, the guard denies any command that would print or
   expand `ANTIGRAVITY_CSRF_TOKEN` in any access syntax (`echo $VAR`, `printenv`,
   `set`, prefix wildcard dumps such as `set ANTIGRAVITY_CSRF*`). Presence tests that
   do not emit the value are allowed. Fail closed: an internal error of the guard
   denies the line. **What it does not do:** it is not a sandbox — a role with a shell
   can still reach the environment through code (python, node, a compiled helper),
   variable indirection, a script file, or an encoded payload. Meta-Project tools never
   read the token; `handoff_channel.py` loopback calls use it in-process only.
10. **Agentapi Monopoly Guard (Antigravity role conversations).** A recorded role
    conversation that runs `agentapi new-conversation` or `agentapi send-message` on
    the command line is denied; the recorded dispatcher conversation is admitted. The
    call is matched by command position (the two-word `language_server agentapi`
    wrapper included) and is fail closed like every guard. **What it does not do:**
    carrier calls launched from inside code, through variable indirection, or by an
    unknown interpreter are beyond the command line's reach — the honest boundary is
    declared verbatim in `skills/relay-handoff/references/dispatcher-loop.md` and
    CHANGELOG 1.0.0-beta.8: these guards stop casual disclosure and casual monopoly
    calls, not a determined role.
11. **What SessionStart injects (read-only, ≤ 4000 chars).** In a Meta-Project
    repository: the classified repository state and facts digest; an Epistemic Alert
    counting open unverified items in `tasks.md` (the same form classification as
    `triage_incident.py check-tasks`); a Memory Advisory when observations/tasks exceed
    compaction thresholds; Post-Compaction Grounding on a compaction-sourced start; and
    inside a recorded Antigravity role conversation the identity block of the recorded
    role (`Meta-Project Identity: actor=… | role=…`) or an explicit UNRESOLVED block
    telling the chat to fail closed and report an unresolved identity; plus, when the
    relay is enabled and packets are pending, the line `Handoff relay: N packet(s)
    pending — <role> (<count>); read with: python scripts/handoff_channel.py list
    --role <your role>`. The hook never writes files and never creates locks.
```

## 4. Command reference mismatches (public scripts vs every documented usage)

Every command string shown in AGENTS.md §5/§6, README.md, README.ru.md, hooks/README.md and all 12 skills was flag-checked against the captured `--help`. Result: **no documented flag has disappeared, no wrong script name, no wrong verb**. The mismatches are all of the "exists but undocumented where it matters" and "not documented anywhere user-facing" kind:

| script | documented at | mismatch |
|---|---|---|
| record_step.py | AGENTS.md:97-102 (commands); **absent** from README.md and README.ru.md scripts sections and from AGENTS.md §2 meta-map | Public script with no README mention at all, despite being the only permitted writer of the ledger that two hooks guards defend. |
| handoff_channel.py | AGENTS.md:24; relay skill; CHANGELOG — **absent** from README.md/README.ru.md scripts sections | The 12-subcommand public CLI (send/list/read/ack/delivered/push/conv-*/serve/doctor) has no entry in the README component map. |
| dist_battery.py | AGENTS.md:24; CHANGELOG beta.7 — **absent** from README.md scripts section and from all skills | Release-engineering tool; a one-line README bullet would suffice for the stable release. |
| sync_dist_branch.py | AGENTS.md:24; CHANGELOG — **absent** from README.md scripts section and from all skills | Same class as dist_battery. |
| check_boundaries.py `--sanction-file/--sanction-base-sha/--sanction-actor` | README.md:209 documents only `--audit-tree`/`--install-hook`/`META_PROJECT_ALLOW_RED_ZONE` | Wave H maintainer-sanction flags exist in `--help` but are undocumented in any user-facing reference (only a test name in docs/decisions_and_roadmap.md:539). |
| record_obs.py `--date` | record-observation SKILL.md parameter list (line 41-48) | Flag exists, undocumented in the skill (cosmetic). |
| handoff_channel.py `read --path-only/--out` | relay-handoff SKILL Phase 5 | Flags exist (useful for the SendToSession flow), undocumented. |
| manage_reports.py `deconflict` | manage SKILL.md:176 shows `deconflict --apply` only | Required `--installation`/`--new-role` not shown (already listed as S3). |

Note (not a finding): an apparent mojibake "treated as approved Ч the [RE-PLANNED] notice" seen in one captured `--help` is a console codepage artifact of the audit environment; the source string at scripts/update_meta_project.py:1219 is correct ("approved — the").

## 5. relay-handoff references (excluding the two files in flux)

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| skills/relay-handoff/references/channel-protocol.md:43-48 | MISSING-med | Provider table lists only `claude-channel`, `zcode-session`, `hook-inbox`. | The skill (SKILL.md:57-61), the engine (`SENDER_DELIVERY_PROVIDERS = ("zcode-session", "antigravity-agentapi")`, handoff_channel.py:112) and CHANGELOG beta.8 ship a fourth provider, `antigravity-agentapi`. | Add the row: "`antigravity-agentapi` \| Antigravity (`orchestrator-hosted`) \| Instant when the conversation is idle, queued when busy \| binding `orchestrator-hosted` + harness `antigravity` + `handoff_relay: enabled`; sender pushes via `push` (agentapi CLI), marks with `delivered --via antigravity-agentapi`." |
| skills/relay-handoff/references/channel-protocol.md:53-54 | STALE-med | "`zcode-session` is the first provider where the sender pushes the text itself, so only there does the sender mark the packet delivered." | handoff_channel.py:112 — antigravity-agentapi is also a sender-push provider with the same sender-side `delivered` marking. | "…`zcode-session` and `antigravity-agentapi` are sender-push providers: only there does the sender mark the packet delivered." |
| chain-protocol.md (whole) | OK | Mode-source order, T1-T3 trust rules, escalation/egress, budget 3+escalation, `OpenSession` before first send, roster/`--mode` admission rules — all match the engine (`resolve_interaction_mode` in verify_identity.py:277-337, exposed as the `interaction_mode` block of `inspect_meta_project.py --json`, inspect_meta_project.py:620-630) and `send --help` (`--attempt` "1..3 (any round on an escalation)"). | No stale statement found against code. `verify_identity.py --check --actor` (line 167) is supported since a5ea3b6. | — |

## 6. Undocumented at the reference level

- Public scripts with no README.md/README.ru.md mention: **record_step.py, handoff_channel.py, dist_battery.py, sync_dist_branch.py** (see table in §4). inspect_meta_project.py and triage_incident.py are documented (README + AGENTS).
- Skills registry: complete — all 12 skills are in AGENTS.md §4 and in README.md's skills list, including the two OPTIONAL ones.
- Team section: the four active roles are in AGENTS.md §7 with per-installation annotations; `.agents/team/**` is in flux and was not judged.
- Hooks: user-facing docs exist (hooks/README.md + README.md:218-222), but two guards and the SessionStart identity/banner behavior are missing from them (§3 above).

## In flux — re-check after it lands

The working tree is being edited concurrently; these files were listed but not judged: scripts/handoff_channel.py, tests/**, skills/manage-meta-project/references/session-launch.md, skills/relay-handoff/references/dispatcher-loop.md, skills/relaunch-team/SKILL.md, skills/decommission-meta-project/SKILL.md, .agents/skills/**, .agents/project_knowledge/architecture.md, weak_spots.md, observations.md, tasks.md, .agents/team/**. For the record: `manage_reports latest`/`doctor`/`conv-*` strings quoted by the in-flux skills matched the code as of this audit; re-verify the honest-boundary quote target (dispatcher-loop.md) once it lands.

## Fifteen findings, ordered by reader impact

1. **templates/reports/manage_report.json** has no `changes[]` / `launch` / orchestration keys, while the manage skill and the report engine require and validate them — the shipped schema example teaches an incomplete report (fix in §2 table).
2. **hooks/README.md §3** omits the two newest guards — the CSRF-token print guard and the agentapi monopoly guard — which are security-relevant behavior currently documented only in a README one-liner and the CHANGELOG (drafted items 9-10).
3. **hooks/README.md** never describes what SessionStart injects in a recorded Antigravity conversation: the identity block or the fail-closed UNRESOLVED block, plus the relay pending banner (drafted item 11).
4. **channel-protocol.md provider table** lacks the `antigravity-agentapi` row and still says zcode-session is the only sender-push provider — an Antigravity user reads a provider table without their provider.
5. **AGENTS.md:20** (§2 meta-map) omits `relay-handoff` and `relaunch-team` from the skills list that its own §4 registers.
6. **AGENTS.md:24** (§2 meta-map) omits `scripts/record_step.py`, the ledger writer that hook guards enforce, while §5 documents its commands.
7. **relay-handoff SKILL.md frontmatter description** (and the same registry line in templates/AGENTS.md:57, resources copy, and root AGENTS.md:59) omits the Antigravity `agentapi` carrier the body implements.
8. **hooks/README.md** is the right home for the drafted "Hooks and guards" text; the guards' honest boundary ("not a sandbox") should be stated there, not only in dispatcher-loop.md and the CHANGELOG.
9. **scan-meta-project SKILL.md:24** claims init automatically invokes scan at the end of initialization — no such invocation exists in the init skill.
10. **README.md/README.ru.md scripts sections** omit record_step.py and handoff_channel.py entirely (and dist_battery.py, sync_dist_branch.py) — the stable release README is not command-complete.
11. **manage SKILL.md:176** shows `deconflict --apply` without its two required flags (`--installation`, `--new-role`) — the command fails exactly as written.
12. **check_boundaries.py Wave H sanction flags** (`--sanction-file/--sanction-base-sha/--sanction-actor`) are undocumented in any user-facing reference.
13. **AGENTS.md §2 meta-map** has no line for the hooks layer at all, although README calls it a first-class component and templates ship it.
14. **templates/AGENTS.md §7** identity line says "using `scripts/verify_identity.py`" where the root passport says "via `scripts/verify_identity.py --check`" — align the template to the root wording.
15. **init SKILL.md:100-101** Scenario 1 fallback outline mixes a bullet with an orphan numbered item "5." (no 2-4) — cosmetic, but this is the fallback an agent executes when the reference is missing.
