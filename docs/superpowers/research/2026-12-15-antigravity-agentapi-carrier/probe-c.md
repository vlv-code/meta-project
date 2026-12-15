# Antigravity native carrier through `agentapi` - recorded probe sample

**Date:** 2026-12-15
**Status:** evidence record written by the dispatcher from the owner's own runs inside Antigravity; a LEAD until the Guardian verifies it (Assignment 8, lane N5)
**Applies to:** Antigravity App 2.38.0 on Windows (the `language_server.exe` binary dated 2026-12-13); commands ran in the agent's own terminal tool (`run_command`, PowerShell)
**Where:** the owner's workstation; the scratch project folder is written as `<scratch folder>`

Labels: FACT = seen in a command output recorded below; DOCS = stated by an official Antigravity docs page; HYPOTHESIS = not verified.

## 1. What the probes set out to decide

The owner's model: the dispatcher is a root conversation, role runs are other root conversations, and the dispatcher drives them through the app's own agent interface, with no install. Three probes were run by the owner on 2026-12-15 at the dispatcher's request:

- Probe A - does the agent's terminal carry the language server address?
- Probe B - does `agentapi` answer from the agent's terminal?
- Probe C - the full loop: start a conversation, let it work, get the reply, wake the dispatcher, resume the conversation.

## 2. Control: the same CLI from outside Antigravity

FACT (dispatcher's own run, a ZCode shell, 2026-12-15):

```
agentapi.bat get-conversation-metadata 00000000-0000-0000-0000-000000000000   -> exit 1
{"error": "ANTIGRAVITY_LS_ADDRESS is not set"}
```

## 3. Probe A - environment of the agent's terminal

FACT (owner's run, App 2.38.0):

```
python -c "import os;print({n: n in os.environ for n in ('ANTIGRAVITY_LS_ADDRESS','ANTIGRAVITY_CSRF_TOKEN','ANTIGRAVITY_CONVERSATION_ID')})"
{'ANTIGRAVITY_LS_ADDRESS': True, 'ANTIGRAVITY_CSRF_TOKEN': True, 'ANTIGRAVITY_CONVERSATION_ID': True}
```

Values were never printed. The dev.to article that first described the injection observed it on v2.40.0; it is already present on 2.38.0.

## 4. Probe B - read-only call from the agent's terminal

FACT (owner's run, a root conversation outside any project folder):

```
agentapi get-conversation-metadata <own conversation id>   -> exit 0
"response": {"conversationMetadata": {"metadata": {
  "parentConversationId": "", "rootConversationId": "<own id>",
  "projectId": "outside-of-project", "workspaceUris": [], "workspaces": [],
  "nestingDepth": 0, "subagentSpec": null,
  "interactionMode": "INTERACTION_MODE_INTERACTIVE",
  "createdAt": "2026-12-04T03:27:44.841421900Z", ... }}}
```

The full answer also carries `initializationStateId`, `environmentId`, `staticConfig`, `executableSpec`, `sourceMetadata`, `mendelExperimentIds` (a long list of internal experiment ids), `agentScript`, `tags`, `replacements`, `sensitivityLevel`, `isBattleModeFork`, `battleModeMetadata`, `remoteControlDetails`.

## 5. Probe C - the full loop

Dispatcher conversation `00d67d04-4187-425e-af00-1afa47e32b81`, opened in `<scratch folder>` as a project.

**Step 1 - return address.** FACT.

```powershell
Write-Output $env:ANTIGRAVITY_CONVERSATION_ID
00d67d04-4187-425e-af00-1afa47e32b81
```

**Step 2 - start.** FACT.

```powershell
agentapi new-conversation --title probe-c "Create hello.txt in the working folder with the single line PONG. Do nothing else. Then send the message DONE to conversation 00d67d04-4187-425e-af00-1afa47e32b81."
```

(Russian prompt in the original.) Exit 0, returned after about 5 seconds without waiting for the task:

```json
{"response": {"newConversation": {
  "prompt": "<the prompt as passed>",
  "conversationId": "891c42af-9268-4ddd-a8ad-0d37c6dcb8d8"}}}
```

**Step 3 - metadata of the new conversation.** FACT. `mendelExperimentIds` omitted by the owner's request.

```json
"response": {"conversationMetadata": {"metadata": {
  "createdAt": "2026-12-15T04:37:13.256704900Z",
  "parentConversationId": "",
  "rootConversationId": "891c42af-9268-4ddd-a8ad-0d37c6dcb8d8",
  "nestingDepth": 0,
  "subagentSpec": null,
  "projectId": "2da48dc7-d670-4e1a-8185-201a0135a91e",
  "workspaceUris": ["file:///c%3A/.../<scratch folder>"],
  "workspaces": [{"workspaceFolderAbsoluteUri": "file:///c:/.../<scratch folder>",
                  "gitRootAbsoluteUri": "", "branchName": "", "repository": {...empty...}}],
  "staticConfig": {
    "codingAgent": {"googleMode": true, "agenticMode": false},
    "launchedMcpServers": [], "commandExecutionPolicy": "eager",
    "enforcedWorkspaceValidation": false, "promptSectionCustomization": null,
    "cascadeConfig": {...}, "mcpServers": [], "customTools": [],
    "skills": null, "agents": null},
  "sourceMetadata": {
    "tool": {"conversationId": "00d67d04-4187-425e-af00-1afa47e32b81", "stepIndex": 5,
             "toolCall": {"id": "call_9702256174603048458", "name": "run_command",
                          "argumentsJson": "{\"CommandLine\":\"agentapi new-conversation --title probe-c ...\", \"NotificationTimeoutSeconds\":60, \"WaitMsBeforeAsync\":10000, ...}"}},
    "hideFromConversationList": false,
    "conversationId": "00d67d04-4187-425e-af00-1afa47e32b81", "stepIndex": 5,
    "rootConversationId": "00d67d04-4187-425e-af00-1afa47e32b81",
    "contentKind": "CONTENT_KIND_CONVERSATION"},
  "interactionMode": "INTERACTION_MODE_INTERACTIVE", ...}}}
```

**The spawned conversation's side.** FACT (its transcript, as the owner copied it): it read the project's `AGENTS.md`, planned two steps (create the file, send `DONE`), created `hello.txt`, verified it by reading, and sent the message with the built-in messaging tool (shown as `Messaged External Agent`, answer `Message sent to "00d67d04-4187-425e-af00-1afa47e32b81".`). No permission prompt is visible in the transcript.

**Step 4 - the reply reaches the dispatcher.** FACT. The dispatcher conversation reported:

```
Incoming message from conversation 891c42af-9268-4ddd-a8ad-0d37c6dcb8d8
(timestamp=2026-12-15T04:37:40Z, priority=MESSAGE_PRIORITY_HIGH): DONE
```

It was reported in a separate short turn that ended with "no further actions performed" after the dispatcher had already finished its previous answer. FACT (closed 2026-12-15): the owner confirmed that this turn appeared without any input - it is the reactive wake-up described by the dev.to article.

**Step 5 - resume the finished conversation.** FACT.

```powershell
agentapi send-message 891c42af-9268-4ddd-a8ad-0d37c6dcb8d8 "Append the word PONG2 as the second line of hello.txt and send DONE to the sender again."
```

Exit 0, returned after about 7 seconds without waiting:

```json
{"response": {"sendMessage": {"recipientId": "891c42af-9268-4ddd-a8ad-0d37c6dcb8d8", "content": "<the content as passed>"}}}
```

The spawned conversation planned again, edited `hello.txt` (verified by reading: line 1 `PONG`, line 2 `PONG2`) and sent `DONE`; the dispatcher reported the second incoming message at `2026-12-15T04:38:24Z`.

**Timeline (UTC):** 04:37:13 conversation created - 04:37:40 first `DONE` - about 04:38:08 `send-message` returned - 04:38:24 second `DONE`.

## 6. Reading

- F1. All three variables are present in the agent's terminal on App 2.38.0 (FACT, section 3).
- F2. `agentapi` answers from the agent's terminal and refuses outside it (FACT, sections 2 to 5).
- F3. `new-conversation` is asynchronous: exit 0 and the new `conversationId` within seconds, before the task runs (FACT).
- F4. The new conversation is a root conversation of the same project: empty `parentConversationId`, itself as `rootConversationId`, `nestingDepth` 0, `subagentSpec` null, the project's `projectId` and workspace inherited from the calling conversation (FACT). No `projectId` was passed.
- F5. The new conversation records its origin: `sourceMetadata.tool.conversationId` is the creating conversation, with the step index and the tool call (FACT).
- F6. The spawned conversation loads the project's `AGENTS.md` and works to completion (FACT).
- F7. The spawned conversation can message the dispatcher by conversation id; the message arrives with `MESSAGE_PRIORITY_HIGH` and a timestamp (FACT).
- F8. `send-message` to a finished conversation resumes it; it runs the new instruction and can reply again (FACT).
- F9. `send-message` is asynchronous too (FACT).
- F10. The agent's terminal tool is `run_command` with its own async parameters (`WaitMsBeforeAsync`, `NotificationTimeoutSeconds`) (FACT, seen in `sourceMetadata`).

## 7. Still open

- O1. Do the framework's hooks (`SessionStart`, `PreToolUse`) fire in a conversation created by `agentapi new-conversation`? HYPOTHESIS until a probe in a repository with the framework installed.
- O2. Permission behaviour: the probe shows no prompt, so the owner's project mode allowed the writes; what a spawned conversation does in the default Request Review mode is not verified (DOCS: subagent permission requests bubble up to the main UI; `/automation` and `agy -p` block unapproved actions automatically).
- O3. Closed on 2026-12-15: the owner confirmed that the idle dispatcher woke without any input (section 5, step 4).
- O4. Semantics of `--as-user`, `--model` and `--profile` (seen in the usage line only).
- O5. `staticConfig.skills` and `staticConfig.agents` are null: whether the spawned conversation loads the project's skills, agents and MCP servers is not verified.
- O6. What `new-conversation` does from a conversation outside any project (DOCS: sidecars creating conversations must have a `projectId`).
- O7. How these conversations are accounted against the plan quota.
- O8. Command-line limits: the text travels through a Windows batch wrapper (`agentapi.bat`); the maximum length and the handling of shell metacharacters are not measured. Bodies of packet size (up to 16384 characters) were not tried.

## 8. Sources

- The owner's pasted command outputs and transcripts of 2026-12-15 (probes A, B, C)
- https://antigravity.google/docs/sidecars - `agentapi` is documented for sidecars (two subcommands)
- https://antigravity.google/docs/subagents - "Agents can communicate with parent agents, subagents, or peer agents whose ID is known"
- https://antigravity.google/docs/faq - the permitted and forbidden uses
- https://antigravity.google/docs/learn/permissions-and-unattended-runs/ - modes and unattended behaviour
- https://dev.to/pulsar-k/undocumented-in-google-antigravity-v240-wake-sleeping-sidebar-sessions-zero-touch-via-peer-lk1 - the third-party article that first described the injected variables and the wake-up (v2.40.0)
- `observations.md` rows of 2026-12-15 (categories `runtime` and `env`)
