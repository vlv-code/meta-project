#!/usr/bin/env python3
"""
adapters/relay.py

Handoff relay CARRIER adapter (W13c split, Assignment 62 — adjudication
h-5e3b45304b2d, the owner's (a) CLI-surface choice, 2026-12-22).

The carrier subcommands of the relay live here: the Antigravity push (the
agentapi CLI doorbell), the loopback ConversationService conv-* lifecycle,
and the Claude Code stdio channel provider (serve) — split out of
scripts/handoff_channel.py, the ENGINE (runtime/Handoff), which keeps
send/list/watch/read/ack/delivered/doctor + the policy, the gates and the
packet store. The doctor delegates the channel protocol self-test to the
`self-test` subcommand below BY PATH (a subprocess string — the engine
never imports the adapter layer; the direction lock stays honest).

Direction: carrier ➔ engine is adapter ➔ runtime (legal); the shared
provider vocabulary (SENDER_DELIVERY_PROVIDERS / PROVIDER_PRECONDITIONS)
stays engine-side per the adjudication — the carrier does not consume it.

Pure Python 3.10+ standard library, zero external dependencies.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, TextIO, Tuple

# The root-package bootstrap (the register §6 mechanism at the root: the
# W15 P2-1 promotion moved the adapter domain out of scripts/_adapters) —
# the repo root AND scripts/ both go on sys.path so the engine imports
# resolve whether relay runs as a module or as a direct script
# (python adapters/relay.py ...).
_REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(_REPO_ROOT), str(_REPO_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:  # the engine (ADR #22 mirror forms — both legs resolve)
    from scripts._common import _error_envelope
    from scripts.verify_identity import (
        resolve_conversation_identity,
        resolve_interaction_mode,
    )
    from scripts.handoff_channel import (
        DISPATCHER_ROLE_ID,
        HANDOFFS_REF,
        HandoffRelayRefusal,
        MAX_BODY_LEN,
        MAX_SUBJECT_LEN,
        REFUSED_CODE,
        REGISTRY_REF,
        ROLE_ID_RE,
        _atomic_write_packet,
        _build_packet,
        _find_packet,
        _generate_packet_id,
        _iter_packet_files,
        _load_and_validate_registry,
        _read_packet_file,
        _require_admitted_actor,
        _require_provider_allowed,
        _require_relay_enabled,
        _require_repo_root,
        _require_valid_role,
        _role_dirs,
    )
except ImportError:  # direct script execution
    from _common import _error_envelope
    from verify_identity import (
        resolve_conversation_identity,
        resolve_interaction_mode,
    )
    from handoff_channel import (
        DISPATCHER_ROLE_ID,
        HANDOFFS_REF,
        HandoffRelayRefusal,
        MAX_BODY_LEN,
        MAX_SUBJECT_LEN,
        REFUSED_CODE,
        REGISTRY_REF,
        ROLE_ID_RE,
        _atomic_write_packet,
        _build_packet,
        _find_packet,
        _generate_packet_id,
        _iter_packet_files,
        _load_and_validate_registry,
        _read_packet_file,
        _require_admitted_actor,
        _require_provider_allowed,
        _require_relay_enabled,
        _require_repo_root,
        _require_valid_role,
        _role_dirs,
    )


# ---------------------------------------------------------------------------
# Carrier constants (moved from the engine at W13c)
# ---------------------------------------------------------------------------
MAX_CHANNEL_CONTENT_LEN = 12000
TRUNCATION_MARKER = "... [truncated]"

# Lane N1 (Assignment 8): the Antigravity native carrier. The message is the
# doorbell (D2) — the pointer line plus the subject; the packet stays the file
# the receiver reads. The transport refusal closes O8 by refusal until lane N4
# measures the batch wrapper. The CSRF token is never read by this module.
AG_CLI_NAME = "agentapi"
AG_CARRIER_REF = "antigravity-agentapi"
AG_MAX_MESSAGE_LEN = 8000  # conservative bound below the cmd.exe limit (8191)
AG_DEFAULT_TIMEOUT_SECONDS = 60
AG_REFUSED_CHARS = frozenset('&|<>^%!"()')  # cmd.exe metacharacters via the wrapper
AG_REFUSED_CONTROL = ("\n", "\r")
AG_ERROR_CAP = 500

DEFAULT_PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "meta-project-handoff", "version": "1.0.0"}

INSTRUCTIONS = (
    "Handoff packets from other meta-project roles arrive as "
    "notifications/claude/channel events carrying meta fields packet_id, "
    "from_role, skill, and authority (plus plan_ref when present). "
    "Obey authority strictly: notify_only = summarize and do not act until "
    "the user approves; approved_plan = act within the referenced plan; "
    "autonomous = act within your role boundaries. "
    "When finished, call handoff_reply with the packet_id, summary text, "
    "and verdict (pass, fail, or info)."
)

HANDOFF_REPLY_TOOL: Dict[str, Any] = {
    "name": "handoff_reply",
    "description": "Send the verdict back to the role that handed off a packet",
    "inputSchema": {
        "type": "object",
        "properties": {
            "packet_id": {
                "type": "string",
                "description": "Packet ID of the handoff being answered",
            },
            "text": {
                "type": "string",
                "description": "Summary or verdict body to deliver back",
            },
            "verdict": {
                "type": "string",
                "enum": ["pass", "fail", "info"],
                "description": "Optional verdict classification",
            },
        },
        "required": ["packet_id", "text"],
        "additionalProperties": False,
    },
}


# ---------------------------------------------------------------------------
# Subcommand: push — Antigravity native carrier (lane N1, Assignment 8)
# ---------------------------------------------------------------------------
def _ag_char_name(char: str) -> str:
    """A renderable name for a refused character (the refusal names it)."""
    if char == "\n":
        return "newline"
    if char == "\r":
        return "carriage return"
    return char


def _ag_cap(text: str) -> str:
    """Cap a relayed child error with a visible marker (never a silent cut)."""
    if len(text) <= AG_ERROR_CAP:
        return text
    return text[:AG_ERROR_CAP] + TRUNCATION_MARKER


def _ag_message_text(
    packet: Dict[str, Any], *, first: bool, full_body: bool
) -> str:
    """D2: the message is the doorbell — the pointer line plus the subject; the
    packet is the file the receiver reads. The first message of a role
    conversation also names the role and the files it activates from. The body
    travels only under the opt-in ``full_body``."""
    packet_id = str(packet.get("packet_id", ""))
    subject = str(packet.get("subject", ""))
    body = str(packet.get("body", ""))
    sender = packet.get("from") if isinstance(packet.get("from"), dict) else {}
    sender_role = str(sender.get("role", "?"))
    addressee = packet.get("to") if isinstance(packet.get("to"), dict) else {}
    to_role = str(addressee.get("role", "?"))
    authority = str(packet.get("authority", "?"))
    read_cmd = (
        f"python scripts/handoff_channel.py read --role {to_role} "
        f"--packet {packet_id}"
    )
    if first:
        head = (
            f"[meta-project handoff] Role {to_role}. Packet {packet_id} from "
            f"{sender_role}, authority {authority}. Read the full packet now: "
            f"{read_cmd}. Activate as this role per AGENTS.md and "
            f".agents/project_knowledge/. Subject: {subject}"
        )
    else:
        head = (
            f"[meta-project handoff] Packet {packet_id} from {sender_role} for "
            f"role {to_role}. Read it: {read_cmd}. Subject: {subject}"
        )
    if full_body:
        return f"{head} {body}"
    return head


def _ag_message_refusal(text: str) -> Optional[HandoffRelayRefusal]:
    """The transport refusal that closes O8 by refusal: a message over the
    wrapper limit, or carrying a character cmd.exe interprets through the batch
    wrapper, is refused — never truncated, never escaped."""
    if len(text) > AG_MAX_MESSAGE_LEN:
        return HandoffRelayRefusal(
            AG_CARRIER_REF,
            "the message exceeds the agentapi wrapper limit",
            f"at most {AG_MAX_MESSAGE_LEN} characters",
            f"length {len(text)}",
            "the pointer-plus-subject doorbell fits; an over-limit body is "
            "refused, never truncated (O8 is measured in lane N4)",
        )
    seen: set = set()
    names: List[str] = []
    for char in text:
        if char in AG_REFUSED_CHARS or char in AG_REFUSED_CONTROL:
            name = _ag_char_name(char)
            if name not in seen:
                seen.add(name)
                names.append(name)
    if names:
        return HandoffRelayRefusal(
            AG_CARRIER_REF,
            "the message carries a character the agentapi wrapper interprets",
            "text without the wrapper metacharacters",
            "offending: " + ", ".join(names),
            "rephrase the subject; the doorbell never truncates (O8 is "
            "measured in lane N4)",
        )
    return None


def _require_push_conversation_allowed(
    repo_root: Path, registry: Dict[str, Any], from_inst: str
) -> None:
    """Enforce dispatcher monopoly when push runs inside an Antigravity chat:
    a recorded non-dispatcher role chat in route mode cannot impersonate the
    dispatcher via --from-actor, while an unrecorded bootstrap chat stays
    admitted for initial deployment."""
    conversation_id = (os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "").strip()
    if not conversation_id:
        return
    try:
        conv_role_id, conv_inst_id, _conv_actor_id = resolve_conversation_identity(
            repo_root, conversation_id
        )
    except ValueError as exc:
        msg = str(exc)
        if "not recorded in any latest manage report" in msg:
            return
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "the calling Antigravity conversation identity could not be verified",
            "an unrecorded bootstrap conversation or a dispatcher conversation",
            msg,
            "repair the manage report launch section before calling push",
        )
    if conv_inst_id != from_inst:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "push cannot cross installation boundaries",
            f"a conversation on installation '{from_inst}'",
            f"conversation '{conversation_id}' belongs to '{conv_inst_id}'",
            "use the --from-actor bound to this conversation's installation",
        )
    mode_info = resolve_interaction_mode(registry, conv_inst_id)
    if conv_role_id != DISPATCHER_ROLE_ID and mode_info.get("mode") == "route":
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"recorded role chat '{conv_role_id}' cannot invoke push in route mode",
            f"a conversation recorded for '{DISPATCHER_ROLE_ID}'",
            f"ANTIGRAVITY_CONVERSATION_ID '{conversation_id}' belongs to '{conv_role_id}'",
            "hand work over via 'send' instead of pushing from a non-dispatcher role chat",
        )


def _require_ag_dispatcher(
    args: argparse.Namespace,
) -> Tuple[Path, Dict[str, Any], str, str]:
    """Enforce Antigravity hosted provider preconditions and dispatcher monopoly
    (both --from-actor and ANTIGRAVITY_CONVERSATION_ID impersonation in route)."""
    repo_root = _require_repo_root(args.repo_root)
    registry = _load_and_validate_registry(repo_root)
    _require_relay_enabled(registry)
    actor_id = args.from_actor.strip()
    _binding, from_role, from_inst = _require_admitted_actor(registry, actor_id)
    _require_provider_allowed(registry, AG_CARRIER_REF, from_inst)
    if from_role != DISPATCHER_ROLE_ID:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"command is reserved for '{DISPATCHER_ROLE_ID}'",
            f"--from-actor bound to '{DISPATCHER_ROLE_ID}'",
            f"actor '{actor_id}' is bound to '{from_role}'",
            "only the intake dispatcher manages or addresses Antigravity conversations; "
            "hand work over via 'send' instead",
        )
    _require_push_conversation_allowed(repo_root, registry, from_inst)
    return repo_root, registry, actor_id, from_inst


def _validate_ag_cli_flag(raw: Optional[str], flag_name: str) -> Optional[str]:
    """Validate optional agentapi CLI flag values (--title / --model) against
    the cmd.exe metacharacter, control-char, and length refusal."""
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"{flag_name} must not be empty",
            f"a non-empty value for {flag_name}",
            f"{flag_name}={raw!r}",
            f"omit {flag_name} or supply a valid non-empty value",
        )
    refusal = _ag_message_refusal(cleaned)
    if refusal is not None:
        raise refusal
    return cleaned


def _cmd_push(args: argparse.Namespace) -> int:
    """Lane N1 + Assignment 10 H1: push a stored packet into an Antigravity role
    conversation through the app's own agentapi CLI. The packet stays pending —
    the sender marks delivery with ``delivered --via antigravity-agentapi`` as
    a separate step (the at-least-once order). The CSRF token is never read:
    the helper inherits the environment to the child and states only the
    presence of ANTIGRAVITY_LS_ADDRESS."""
    repo_root, registry, _actor_id, _from_inst = _require_ag_dispatcher(args)
    role_id = _require_valid_role(registry, args.role, "--role")

    title = _validate_ag_cli_flag(getattr(args, "title", None), "--title")
    model = _validate_ag_cli_flag(getattr(args, "model", None), "--model")
    conversation = (args.conversation or "").strip() or None
    if conversation is not None and model is not None:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "--model is not supported when targeting an existing --conversation",
            "push without --model on send-message (model is set at conversation creation)",
            f"--conversation={conversation!r} with --model={model!r}",
            "omit --model when pushing to an existing conversation, or pass --model to conv-create-idle",
        )

    packet_id = (args.packet or "").strip()
    inbox_dir, delivered_dir = _role_dirs(repo_root, role_id)
    found = _find_packet(inbox_dir, packet_id)
    if found is None:
        if _find_packet(delivered_dir, packet_id) is not None:
            raise HandoffRelayRefusal(
                f"{HANDOFFS_REF}/{role_id}/delivered",
                f"packet '{packet_id}' is not pending (already delivered)",
                f"a pending packet '{packet_id}' in inbox/",
                "packet is already in delivered/",
                "no further push is needed",
            )
        raise HandoffRelayRefusal(
            f"{HANDOFFS_REF}/{role_id}/inbox",
            f"unknown packet '{packet_id}'",
            f"a pending packet '{packet_id}' in inbox/",
            "packet not found",
            "run 'list' to see pending packet ids",
        )
    _src_path, packet = found
    addressee = packet.get("to") if isinstance(packet.get("to"), dict) else {}
    if addressee.get("role") != role_id:
        raise HandoffRelayRefusal(
            f"{HANDOFFS_REF}/{role_id}",
            f"packet '{packet_id}' is not addressed to '{role_id}'",
            f"a packet addressed to '{role_id}'",
            f"addressed to '{addressee.get('role')}'",
            "push the packet the target role owns",
        )

    text = _ag_message_text(
        packet, first=conversation is None, full_body=args.full_body
    )
    refusal = _ag_message_refusal(text)
    if refusal is not None:
        raise refusal

    if "ANTIGRAVITY_LS_ADDRESS" not in os.environ:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "ANTIGRAVITY_LS_ADDRESS is not set",
            "the Antigravity agent terminal environment",
            "the variable is absent",
            "run push from inside an Antigravity agent terminal",
        )

    cli = shutil.which(AG_CLI_NAME)
    if cli is None:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"the {AG_CLI_NAME} CLI is not on PATH",
            f"an executable named {AG_CLI_NAME}",
            "not found",
            "run inside Antigravity, where the app CLI is on PATH",
        )

    if conversation is not None:
        argv = [cli, "send-message"]
        if title is not None:
            argv.append(f"--title={title}")
        argv.extend([conversation, text])
    else:
        argv = [cli, "new-conversation"]
        if model is not None:
            argv.append(f"--model={model}")
        if title is not None:
            argv.append(f"--title={title}")
        argv.append(text)

    timeout = args.timeout_seconds
    if timeout is None:
        timeout = AG_DEFAULT_TIMEOUT_SECONDS
    try:
        proc = subprocess.run(argv, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"the {AG_CLI_NAME} call timed out after {timeout}s",
            f"a call completing within {timeout}s",
            "the call hung",
            "retry, or raise --timeout-seconds",
        )
    except OSError as exc:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"the {AG_CLI_NAME} call could not run",
            "a runnable CLI",
            str(exc),
            "verify the agentapi wrapper on PATH",
        )

    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"the {AG_CLI_NAME} call exited {proc.returncode}",
            "exit code 0",
            f"exit {proc.returncode}: {_ag_cap(stderr or stdout)}",
            "the raw non-secret error is relayed above; inspect the carrier",
        )
    try:
        answer = json.loads(stdout)
    except ValueError:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "the answer is not the expected JSON",
            "a JSON object",
            _ag_cap(stdout),
            "the carrier is documented for sidecars only; the answer shape "
            "may change",
        )
    response = answer.get("response") if isinstance(answer, dict) else None
    if conversation is not None:
        block = response.get("sendMessage") if isinstance(response, dict) else None
        conv_id = block.get("recipientId") if isinstance(block, dict) else None
    else:
        block = response.get("newConversation") if isinstance(response, dict) else None
        conv_id = block.get("conversationId") if isinstance(block, dict) else None
    if not isinstance(conv_id, str) or not conv_id.strip():
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "the answer carries an empty conversationId",
            "a non-empty conversation id",
            f"conversationId={conv_id!r}",
            "the carrier did not name the conversation; inspect the raw answer",
        )

    if args.json:
        print(
            json.dumps(
                {"ok": True, "conversation_id": conv_id, "response": response},
                ensure_ascii=False,
            )
        )
    else:
        print(
            f"[OK] Pushed packet {packet_id} to conversation {conv_id} "
            f"via {AG_CLI_NAME}"
        )
        print(json.dumps(response, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# Subcommands: conv-* — Hardened loopback ConversationService client (Lane H2)
# ---------------------------------------------------------------------------
def _scrub_secret(text: str, secret: str) -> str:
    """Defense-in-depth scrubbing ensuring secret never appears in output."""
    if not secret:
        return text
    return text.replace(secret, "[REDACTED]")


def _ag_parse_loopback_address(raw_addr: Optional[str]) -> Tuple[str, int]:
    """Validate ANTIGRAVITY_LS_ADDRESS strictly as loopback <host>:<port> BEFORE
    reading ANTIGRAVITY_CSRF_TOKEN. Refuses schemes, userinfo, paths, queries,
    fragments, invalid ports, and non-loopback hosts fail-closed."""
    if raw_addr is None or not raw_addr.strip():
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "ANTIGRAVITY_LS_ADDRESS is not set",
            "a loopback <host>:<port> in ANTIGRAVITY_LS_ADDRESS",
            "the variable is absent or empty",
            "run inside an Antigravity agent terminal",
        )
    raw = raw_addr.strip()
    if (
        any(ch.isspace() for ch in raw)
        or "://" in raw
        or "@" in raw
        or "/" in raw
        or "?" in raw
        or "#" in raw
    ):
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "ANTIGRAVITY_LS_ADDRESS must be a bare <host>:<port> without scheme, credentials, path, or query",
            "loopback <host>:<port>",
            raw,
            "provide a bare loopback host:port in ANTIGRAVITY_LS_ADDRESS",
        )
    if raw.startswith("["):
        end_bracket = raw.find("]:")
        if end_bracket <= 1:
            raise HandoffRelayRefusal(
                AG_CARRIER_REF,
                "ANTIGRAVITY_LS_ADDRESS has invalid bracketed IPv6 host:port",
                "[::1]:<port>",
                raw,
                "provide a valid loopback [host]:port",
            )
        host = raw[1:end_bracket]
        port_str = raw[end_bracket + 2 :]
    else:
        if raw.count(":") != 1:
            raise HandoffRelayRefusal(
                AG_CARRIER_REF,
                "ANTIGRAVITY_LS_ADDRESS must have exactly one host:port separator",
                "loopback <host>:<port>",
                raw,
                "provide a bare loopback host:port in ANTIGRAVITY_LS_ADDRESS",
            )
        host, port_str = raw.split(":", 1)
    if not host or not port_str.isdigit():
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "ANTIGRAVITY_LS_ADDRESS must carry a valid host and numeric port",
            "loopback <host>:<port> with port 1..65535",
            raw,
            "provide a valid loopback host:port",
        )
    port = int(port_str)
    if not (1 <= port <= 65535):
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "ANTIGRAVITY_LS_ADDRESS port is out of range",
            "port 1..65535",
            str(port),
            "provide a valid loopback port",
        )
    if host.lower() != "localhost":
        try:
            ip_obj = ipaddress.ip_address(host)
        except ValueError:
            raise HandoffRelayRefusal(
                AG_CARRIER_REF,
                "ANTIGRAVITY_LS_ADDRESS host is not a valid loopback address",
                "localhost, 127.0.0.1, ::1, or a loopback IP",
                host,
                "refuse non-loopback targets before reading ANTIGRAVITY_CSRF_TOKEN",
            )
        if not ip_obj.is_loopback:
            raise HandoffRelayRefusal(
                AG_CARRIER_REF,
                "ANTIGRAVITY_LS_ADDRESS host is non-loopback",
                "a loopback address (localhost, 127.0.0.1, ::1)",
                host,
                "ConversationService calls are strictly loopback-only",
            )
    return host, port


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Fail-closed HTTP redirect handler preventing header/token exfiltration."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(
            req.full_url, code, f"HTTP redirect ({code}) refused", headers, fp
        )

    def http_error_302(self, req, fp, code, msg, headers):
        raise urllib.error.HTTPError(
            req.full_url, code, f"HTTP redirect ({code}) refused", headers, fp
        )

    http_error_301 = http_error_302
    http_error_303 = http_error_302
    http_error_307 = http_error_302
    http_error_308 = http_error_302


def _ag_conv_rpc(
    method: str,
    payload: Dict[str, Any],
    *,
    timeout_seconds: int = AG_DEFAULT_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    """Execute one Connect-JSON POST against loopback ConversationService."""
    host, port = _ag_parse_loopback_address(os.environ.get("ANTIGRAVITY_LS_ADDRESS"))
    token = (os.environ.get("ANTIGRAVITY_CSRF_TOKEN") or "").strip()
    if not token:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "ANTIGRAVITY_CSRF_TOKEN is not set",
            "non-empty ANTIGRAVITY_CSRF_TOKEN in the Antigravity terminal environment",
            "the variable is absent or empty",
            "run inside an Antigravity agent terminal",
        )

    netloc = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    url = f"http://{netloc}/product.v1.ConversationService/{method}"
    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body_bytes,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": token,
        },
    )
    # Lane C (defect 03): the explicit empty ProxyHandler suppresses the default
    # environment-derived one — build_opener skips a default handler when its
    # class is passed again — so an HTTP_PROXY in the environment can never
    # divert a loopback ConversationService call. The redirect refusal stays.
    opener = urllib.request.build_opener(
        _NoRedirectHandler(), urllib.request.ProxyHandler({})
    )
    try:
        with opener.open(req, timeout=timeout_seconds) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = str(exc.reason or "")
        detail = _ag_cap(_scrub_secret(err_body or str(exc.reason or ""), token))
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"ConversationService/{method} returned HTTP {exc.code}",
            "HTTP 200 JSON response",
            f"HTTP {exc.code}: {detail}",
            "verify ConversationService reachability and request parameters",
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        detail = _ag_cap(_scrub_secret(str(exc), token))
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"ConversationService/{method} transport failure",
            "reachable loopback ConversationService",
            detail,
            "verify Antigravity language server is running on ANTIGRAVITY_LS_ADDRESS",
        )

    clean_raw = _scrub_secret(raw, token)
    try:
        parsed = json.loads(clean_raw) if clean_raw.strip() else {}
    except ValueError:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"ConversationService/{method} returned non-JSON response",
            "a JSON object",
            _ag_cap(clean_raw),
            "inspect the ConversationService endpoint",
        )
    if not isinstance(parsed, dict):
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"ConversationService/{method} returned non-object JSON",
            "a JSON object",
            type(parsed).__name__,
            "inspect the ConversationService response shape",
        )
    return parsed


def _ag_require_answered(method: str, resp: Dict[str, Any]) -> Dict[str, Any]:
    """Lane C (defect 04): an empty answer is a refusal, never a success.

    An empty body, whitespace or ``{}`` carries no evidence that the
    ConversationService handled the call; reporting it as success would let a
    silent endpoint masquerade as an applied change.
    """
    if not resp:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"ConversationService/{method} returned an empty answer",
            "a non-empty JSON object answering the call",
            "empty response body (no fields at all)",
            "verify the Antigravity language server handled the call; an empty "
            "answer is not evidence that anything happened",
        )
    return resp


def _ag_require_same_conversation(method: str, resp: Dict[str, Any], conv_id: str) -> None:
    """Lane C (defect 04): an answer about another conversation is a refusal."""
    resp_id = resp.get("id")
    if isinstance(resp_id, str) and resp_id.strip() and resp_id != conv_id:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            f"ConversationService/{method} answered about another conversation",
            f"the requested conversation id {conv_id}",
            f"id {resp_id!r}",
            "inspect the ConversationService endpoint and the request payload",
        )


def _ag_annotations_cover(requested: Dict[str, Any], candidate: Any) -> bool:
    """True when candidate is a mapping carrying every requested value."""
    if not isinstance(candidate, dict):
        return False
    return all(candidate.get(key) == value for key, value in requested.items())


def _cmd_conv_create_idle(args: argparse.Namespace) -> int:
    _require_ag_dispatcher(args)
    payload: Dict[str, Any] = {}
    project_id = (
        args.project_id
        if args.project_id is not None
        else os.environ.get("ANTIGRAVITY_PROJECT_ID") or ""
    ).strip()
    if project_id:
        payload["projectId"] = project_id
    if args.title is not None and args.title.strip():
        payload["title"] = args.title.strip()
    if args.model is not None and args.model.strip():
        payload["model"] = args.model.strip()
    if args.tags:
        payload["tags"] = [t for t in args.tags if t.strip()]

    resp = _ag_conv_rpc(
        "CreateConversation", payload, timeout_seconds=args.timeout_seconds
    )
    conv = resp.get("conversation") if isinstance(resp.get("conversation"), dict) else {}
    conv_id = conv.get("id")
    if not isinstance(conv_id, str) or not conv_id.strip():
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "CreateConversation returned no conversation.id",
            "non-empty conversation.id",
            repr(conv_id),
            "inspect ConversationService CreateConversation response",
        )
    if args.json:
        print(
            json.dumps(
                {"ok": True, "conversation_id": conv_id, "conversation": conv},
                ensure_ascii=False,
            )
        )
    else:
        print(f"[OK] Created idle conversation: {conv_id}")
    return 0


def _cmd_conv_status(args: argparse.Namespace) -> int:
    _require_ag_dispatcher(args)
    conv_id = (args.conversation or "").strip()
    if not conv_id:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "--conversation must be non-empty",
            "a conversation UUID",
            repr(args.conversation),
            "pass --conversation <uuid>",
        )
    resp = _ag_conv_rpc(
        "GetConversation",
        {"conversationId": conv_id},
        timeout_seconds=args.timeout_seconds,
    )
    _ag_require_answered("GetConversation", resp)
    _ag_require_same_conversation("GetConversation", resp, conv_id)
    state = resp.get("state") if isinstance(resp.get("state"), dict) else {}
    annotations = resp.get("annotations") if isinstance(resp.get("annotations"), dict) else {}
    run_state = state.get("runState") or "unknown"
    update_time = state.get("updateTime") or ""
    if args.json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "conversation_id": resp.get("id") or conv_id,
                    "run_state": run_state,
                    "update_time": update_time,
                    "annotations": annotations,
                    "conversation": resp,
                },
                ensure_ascii=False,
            )
        )
    else:
        title = annotations.get("title") or ""
        archived = annotations.get("archived")
        print(
            f"[OK] Conversation {resp.get('id') or conv_id}: "
            f"runState={run_state}, archived={archived}, title={title!r}, updateTime={update_time}"
        )
    return 0


def _cmd_conv_update(args: argparse.Namespace) -> int:
    _require_ag_dispatcher(args)
    conv_id = (args.conversation or "").strip()
    if not conv_id:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "--conversation must be non-empty",
            "a conversation UUID",
            repr(args.conversation),
            "pass --conversation <uuid>",
        )
    annotations: Dict[str, Any] = {}
    if args.title is not None:
        annotations["title"] = args.title
    if args.archive:
        annotations["archived"] = True
    elif args.unarchive:
        annotations["archived"] = False
    if args.pin:
        annotations["pinned"] = True
    elif args.unpin:
        annotations["pinned"] = False
    if args.tags:
        annotations["tags"] = [t for t in args.tags if t.strip()]
    if not annotations:
        raise HandoffRelayRefusal(
            AG_CARRIER_REF,
            "conv-update requires at least one annotation change",
            "one of --title, --archive, --unarchive, --pin, --unpin, or --tag",
            "no annotation flags supplied",
            "specify at least one annotation field to update",
        )
    # Lane C (defect 04): success is reported only on the answer's own
    # confirmation, or on a read-back that shows the requested annotations
    # applied. Anything else — an empty answer, another conversation, an
    # unchanged value — is a refusal, and the requested values are never
    # echoed back as applied.
    try:
        resp = _ag_conv_rpc(
            "UpdateConversation",
            {"conversationId": conv_id, "annotations": annotations},
            timeout_seconds=args.timeout_seconds,
        )
        _ag_require_answered("UpdateConversation", resp)
        _ag_require_same_conversation("UpdateConversation", resp, conv_id)
        confirmed_by = ""
        confirmed_annotations: Dict[str, Any] = {}
        if _ag_annotations_cover(annotations, resp.get("annotations")):
            confirmed_by = "response"
            confirmed_annotations = resp["annotations"]
        else:
            readback = _ag_conv_rpc(
                "GetConversation",
                {"conversationId": conv_id},
                timeout_seconds=args.timeout_seconds,
            )
            _ag_require_answered("GetConversation", readback)
            _ag_require_same_conversation("GetConversation", readback, conv_id)
            if _ag_annotations_cover(annotations, readback.get("annotations")):
                confirmed_by = "readback"
                confirmed_annotations = readback["annotations"]
        if not confirmed_by:
            raise HandoffRelayRefusal(
                AG_CARRIER_REF,
                "UpdateConversation returned no confirmation of the requested annotations",
                "the response's own annotations covering every requested value, or "
                "a read-back showing them applied",
                "neither the answer nor the read-back carries the requested values",
                "run conv-status to see the actual state; an unconfirmed update is "
                "not evidence that anything was applied",
            )
    except HandoffRelayRefusal as exc:
        if args.json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "conversation_id": conv_id,
                        "confirmed": False,
                        "detail": exc.reason,
                    },
                    ensure_ascii=False,
                )
            )
        raise
    if args.json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "conversation_id": resp.get("id") or conv_id,
                    "confirmation": confirmed_by,
                    "annotations": confirmed_annotations,
                    "conversation": resp,
                },
                ensure_ascii=False,
            )
        )
    else:
        print(f"[OK] Updated conversation {resp.get('id') or conv_id} (confirmed by {confirmed_by})")
    return 0


def _cmd_conv_list(args: argparse.Namespace) -> int:
    _require_ag_dispatcher(args)
    payload: Dict[str, Any] = {"includeArchived": bool(args.include_archived)}
    if not args.all_projects:
        project_id = (
            args.project_id
            if args.project_id is not None
            else os.environ.get("ANTIGRAVITY_PROJECT_ID") or ""
        ).strip()
        if project_id:
            payload["projectId"] = project_id
    if args.tags:
        payload["tags"] = [t for t in args.tags if t.strip()]
    if args.page_size is not None:
        if not (1 <= args.page_size <= 100):
            raise HandoffRelayRefusal(
                AG_CARRIER_REF,
                "--page-size must be between 1 and 100",
                "integer 1..100",
                str(args.page_size),
                "pass a valid --page-size in 1..100",
            )
        payload["pageSize"] = args.page_size

    resp = _ag_conv_rpc(
        "ListConversations", payload, timeout_seconds=args.timeout_seconds
    )
    _ag_require_answered("ListConversations", resp)
    convs = resp.get("conversations") if isinstance(resp.get("conversations"), list) else []
    next_token = resp.get("nextPageToken") or ""
    if args.json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "conversations": convs,
                    "next_page_token": next_token,
                },
                ensure_ascii=False,
            )
        )
    else:
        print(f"[OK] Listed {len(convs)} conversation(s)")
        for item in convs:
            if not isinstance(item, dict):
                continue
            ann = item.get("annotations") if isinstance(item.get("annotations"), dict) else {}
            st = item.get("state") if isinstance(item.get("state"), dict) else {}
            print(
                f"  - {item.get('id', '?')} | runState={st.get('runState', '?')} | "
                f"archived={ann.get('archived', False)} | title={ann.get('title', '')!r}"
            )
    return 0


# ---------------------------------------------------------------------------
# Subcommand: serve — Claude Code MCP Channel Provider
# ---------------------------------------------------------------------------
def _truncate_channel_content(subject: str, body: str) -> str:
    content = f"{subject}\n\n{body}"
    if len(content) <= MAX_CHANNEL_CONTENT_LEN:
        return content
    keep = MAX_CHANNEL_CONTENT_LEN - len(TRUNCATION_MARKER)
    return content[:keep] + TRUNCATION_MARKER


def _build_channel_meta(packet: Dict[str, Any]) -> Dict[str, str]:
    from_info = packet.get("from") if isinstance(packet.get("from"), dict) else {}
    to_info = packet.get("to") if isinstance(packet.get("to"), dict) else {}
    meta: Dict[str, str] = {
        "packet_id": str(packet.get("packet_id") or ""),
        "kind": str(packet.get("kind") or ""),
        "from_role": str(from_info.get("role") or ""),
        "from_actor": str(from_info.get("actor_id") or ""),
        "authority": str(packet.get("authority") or "notify_only"),
        "to_role": str(to_info.get("role") or ""),
    }
    skill = packet.get("skill")
    if skill is not None and str(skill):
        meta["skill"] = str(skill)
    plan_ref = packet.get("plan_ref")
    if plan_ref is not None and str(plan_ref):
        meta["plan_ref"] = str(plan_ref)
    return meta


class ChannelServer:
    """Newline-delimited JSON-RPC 2.0 MCP server declaring claude/channel."""

    def __init__(
        self,
        repo_root: Path,
        role_id: str,
        actor_id: str,
        installation_id: str,
        registry: Dict[str, Any],
        in_stream: TextIO,
        out_stream: TextIO,
        err_stream: TextIO,
        poll_ms: int = 1000,
    ) -> None:
        self.repo_root = repo_root
        self.role_id = role_id
        self.actor_id = actor_id
        self.installation_id = installation_id
        self.registry = registry
        self.in_stream = in_stream
        self.out_stream = out_stream
        self.err_stream = err_stream
        self.poll_interval = max(poll_ms, 1) / 1000.0

        self._write_lock = threading.Lock()
        self._poll_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._poller: Optional[threading.Thread] = None
        self._bad_files: set[str] = set()

    def _log(self, message: str) -> None:
        try:
            self.err_stream.write(f"[handoff-channel] {message}\n")
            self.err_stream.flush()
        except OSError:
            pass

    def _send_json(self, payload: Dict[str, Any]) -> None:
        line = json.dumps(payload, ensure_ascii=False) + "\n"
        with self._write_lock:
            self.out_stream.write(line)
            self.out_stream.flush()

    def _send_result(self, req_id: Any, result: Dict[str, Any]) -> None:
        self._send_json({"jsonrpc": "2.0", "id": req_id, "result": result})

    def _send_error(self, req_id: Any, code: int, message: str) -> None:
        self._send_json(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": code, "message": message},
            }
        )

    def _start_poller(self) -> None:
        with self._poll_lock:
            if self._poller is not None:
                return
            self._poller = threading.Thread(
                target=self._poll_loop, name="handoff-poller", daemon=True
            )
            self._poller.start()

    def _deliver_pending(self) -> None:
        inbox_dir, delivered_dir = _role_dirs(self.repo_root, self.role_id)
        for path in _iter_packet_files(inbox_dir):
            if self._stop_event.is_set():
                return
            if path.name in self._bad_files:
                continue
            packet = _read_packet_file(path)
            if packet is None:
                self._bad_files.add(path.name)
                self._log(f"skipping unreadable/malformed packet file: {path.name}")
                continue
            subject = str(packet.get("subject") or "")
            body = str(packet.get("body") or "")
            notification = {
                "jsonrpc": "2.0",
                "method": "notifications/claude/channel",
                "params": {
                    "content": _truncate_channel_content(subject, body),
                    "meta": _build_channel_meta(packet),
                },
            }
            delivered_dir.mkdir(parents=True, exist_ok=True)
            dest = delivered_dir / path.name
            # At-least-once: send first, mark afterwards. A crash between the two
            # re-sends the packet on the next start (the receiver de-duplicates by
            # packet_id); the reverse order could lose a packet silently.
            try:
                self._send_json(notification)
            except OSError as exc:
                self._log(f"stdout write failed while delivering {path.name}: {exc}")
                self._stop_event.set()
                return
            try:
                os.replace(path, dest)
            except FileNotFoundError:
                continue
            except OSError as exc:
                # Sent but still pending on disk: stop instead of re-sending it
                # on every poll; the receiver can `ack` it by hand.
                self._log(f"sent but not moved to delivered/: {path.name}: {exc}")
                self._stop_event.set()
                return

    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._deliver_pending()
            except Exception as exc:  # keep poller alive on unexpected fs glitches
                self._log(f"poller error: {exc}")
            self._stop_event.wait(self.poll_interval)

    def _handle_handoff_reply(self, arguments: Any) -> Dict[str, Any]:
        if not isinstance(arguments, dict):
            return {
                "content": [{"type": "text", "text": "arguments must be an object"}],
                "isError": True,
            }
        allowed_keys = {"packet_id", "text", "verdict"}
        extra = set(arguments.keys()) - allowed_keys
        if extra:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"unexpected argument(s): {', '.join(sorted(extra))}",
                    }
                ],
                "isError": True,
            }
        packet_id = arguments.get("packet_id")
        text = arguments.get("text")
        verdict = arguments.get("verdict")
        if not isinstance(packet_id, str) or not packet_id.strip():
            return {
                "content": [{"type": "text", "text": "packet_id must be a non-empty string"}],
                "isError": True,
            }
        if not isinstance(text, str) or not text.strip():
            return {
                "content": [{"type": "text", "text": "text must be a non-empty string"}],
                "isError": True,
            }
        body = text.replace("\r\n", "\n").replace("\r", "\n")
        if len(body) > MAX_BODY_LEN or "\x00" in body:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"text must be <= {MAX_BODY_LEN} chars without null bytes",
                    }
                ],
                "isError": True,
            }
        if verdict is not None and verdict not in ("pass", "fail", "info"):
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"invalid verdict {verdict!r}; expected pass, fail, or info",
                    }
                ],
                "isError": True,
            }

        packet_id = packet_id.strip()
        inbox_dir, delivered_dir = _role_dirs(self.repo_root, self.role_id)
        # The poller may still be moving the file inbox -> delivered right
        # after the notification went out (at-least-once order): look in both
        # places and give the move a moment instead of reporting "unknown".
        found = None
        for _ in range(25):
            found = _find_packet(delivered_dir, packet_id) or _find_packet(inbox_dir, packet_id)
            if found is not None:
                break
            time.sleep(0.02)
        if found is None:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"Unknown packet_id '{packet_id}' in {self.role_id} delivered/ or inbox/",
                    }
                ],
                "isError": True,
            }
        _, original = found
        orig_from = original.get("from")
        target_role = orig_from.get("role") if isinstance(orig_from, dict) else None
        if (
            not isinstance(target_role, str)
            or not ROLE_ID_RE.match(target_role)
            or target_role not in (self.registry.get("roles") or {})
        ):
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"Original packet sender role {target_role!r} is not a valid registered role",
                    }
                ],
                "isError": True,
            }

        orig_subject = str(original.get("subject") or "").replace("\r", " ").replace("\n", " ")
        reply_subject = f"Re: {orig_subject}"[:MAX_SUBJECT_LEN]
        reply_facts: Dict[str, str] = {"verdict": str(verdict)} if verdict is not None else {}
        new_id = _generate_packet_id()
        reply_packet, filename = _build_packet(
            kind="reply",
            packet_id=new_id,
            in_reply_to=packet_id,
            from_role=self.role_id,
            from_actor=self.actor_id,
            from_installation=self.installation_id,
            to_role=target_role,
            skill=None,
            authority="notify_only",
            plan_ref=None,
            subject=reply_subject,
            body=body,
            facts=reply_facts,
        )
        target_inbox, _ = _role_dirs(self.repo_root, target_role)
        written = _atomic_write_packet(target_inbox, filename, reply_packet)
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Reply {new_id} queued for {target_role}: {written}",
                }
            ],
            "isError": False,
        }

    def _handle_message(self, msg: Any) -> None:
        if not isinstance(msg, dict):
            self._log(f"ignoring non-object JSON-RPC payload: {type(msg).__name__}")
            return
        method = msg.get("method")
        has_id = "id" in msg
        req_id = msg.get("id")
        params = msg.get("params")

        if method == "notifications/initialized":
            self._start_poller()
            return

        if not has_id:
            # Other notifications are ignored per contract.
            return

        if method == "initialize":
            client_version = None
            if isinstance(params, dict):
                pv = params.get("protocolVersion")
                if isinstance(pv, str) and pv.strip():
                    client_version = pv.strip()
            self._send_result(
                req_id,
                {
                    "protocolVersion": client_version or DEFAULT_PROTOCOL_VERSION,
                    "capabilities": {
                        "experimental": {"claude/channel": {}},
                        "tools": {},
                    },
                    "serverInfo": SERVER_INFO,
                    "instructions": INSTRUCTIONS,
                },
            )
            return

        if method == "ping":
            self._send_result(req_id, {})
            return

        if method == "tools/list":
            self._send_result(req_id, {"tools": [HANDOFF_REPLY_TOOL]})
            return

        if method == "tools/call":
            if not isinstance(params, dict):
                self._send_error(req_id, -32602, "tools/call params must be an object")
                return
            tool_name = params.get("name")
            if tool_name != "handoff_reply":
                self._send_error(req_id, -32602, f"Unknown tool: {tool_name!r}")
                return
            result = self._handle_handoff_reply(params.get("arguments", {}))
            self._send_result(req_id, result)
            return

        self._send_error(req_id, -32601, f"Method not found: {method!r}")

    def run(self) -> int:
        try:
            while not self._stop_event.is_set():
                line = self.in_stream.readline()
                if line == "":
                    break
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    msg = json.loads(stripped)
                except json.JSONDecodeError as exc:
                    self._log(f"malformed JSON line ignored: {exc}")
                    continue
                self._handle_message(msg)
        finally:
            self._stop_event.set()
            with self._poll_lock:
                poller = self._poller
            if poller is not None and poller.is_alive():
                poller.join(timeout=2.0)
        return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    if args.poll_ms is not None and args.poll_ms < 1:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--poll-ms must be a positive integer",
            "--poll-ms >= 1",
            f"--poll-ms={args.poll_ms}",
            "pass a positive millisecond polling interval",
        )
    repo_root = _require_repo_root(args.repo_root)
    registry = _load_and_validate_registry(repo_root)
    _require_relay_enabled(registry)
    role_id = _require_valid_role(registry, args.role, "--role")
    _, actor_role, actor_inst = _require_admitted_actor(registry, args.from_actor)
    if actor_role != role_id:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            "--from-actor role does not match --role",
            f"an admitted binding for role '{role_id}'",
            f"--from-actor resolves to role '{actor_role}'",
            "pass the actor_id belonging to --role",
        )

    server = ChannelServer(
        repo_root=repo_root,
        role_id=role_id,
        actor_id=args.from_actor.strip(),
        installation_id=actor_inst,
        registry=registry,
        in_stream=sys.stdin,
        out_stream=sys.stdout,
        err_stream=sys.stderr,
        poll_ms=args.poll_ms,
    )
    return server.run()


# ---------------------------------------------------------------------------
# Subcommand: doctor (with in-process protocol self-test)
# ---------------------------------------------------------------------------
class _QueueStream:
    """In-memory line stream backed by queue.Queue for in-process self-test."""

    def __init__(self) -> None:
        self._q: queue.Queue[Optional[str]] = queue.Queue()
        self._closed = False

    def write(self, data: str) -> int:
        if not self._closed:
            self._q.put(data)
        return len(data)

    def flush(self) -> None:
        return None

    def readline(self, timeout: float = 5.0) -> str:
        try:
            item = self._q.get(timeout=timeout)
        except queue.Empty:
            return ""
        if item is None:
            return ""
        return item

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._q.put(None)


def _run_protocol_self_test() -> None:
    """Exercise ChannelServer end-to-end inside an isolated temp directory."""
    with tempfile.TemporaryDirectory(prefix="handoff_selftest_") as tmpdir:
        tmp_root = Path(tmpdir).resolve()
        sender_actor = "selftest/app::claude-code::cc-main::role-sender"
        receiver_actor = "selftest/app::claude-code::cc-main::role-receiver"
        registry: Dict[str, Any] = {
            "schema_version": "1.1.0",
            "project_id": "selftest/app",
            "installations": {
                "cc-main": {"harness_id": "claude-code", "status": "active"}
            },
            "roles": {
                "role-sender": {
                    "bindings": {
                        "cc-main": {"actor_id": sender_actor, "status": "active"}
                    }
                },
                "role-receiver": {
                    "bindings": {
                        "cc-main": {"actor_id": receiver_actor, "status": "active"}
                    }
                },
            },
            "scenario": {"profile": "active_development", "handoff_relay": "enabled"},
        }

        c2s = _QueueStream()
        s2c = _QueueStream()
        err = _QueueStream()
        server = ChannelServer(
            repo_root=tmp_root,
            role_id="role-receiver",
            actor_id=receiver_actor,
            installation_id="cc-main",
            registry=registry,
            in_stream=c2s,  # type: ignore[arg-type]
            out_stream=s2c,  # type: ignore[arg-type]
            err_stream=err,  # type: ignore[arg-type]
            poll_ms=20,
        )
        srv_thread = threading.Thread(target=server.run, daemon=True)
        srv_thread.start()

        try:
            # 1. initialize
            c2s.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {"protocolVersion": "2025-06-18"},
                    }
                )
                + "\n"
            )
            init_resp = json.loads(s2c.readline(timeout=3.0))
            if (
                init_resp.get("result", {})
                .get("capabilities", {})
                .get("experimental", {})
                .get("claude/channel")
                != {}
            ):
                raise RuntimeError("self-test: initialize missing claude/channel capability")

            # 2. notifications/initialized + deliver one packet
            pkt_id = _generate_packet_id()
            pkt, fname = _build_packet(
                kind="handoff",
                packet_id=pkt_id,
                in_reply_to=None,
                from_role="role-sender",
                from_actor=sender_actor,
                from_installation="cc-main",
                to_role="role-receiver",
                skill=None,
                authority="notify_only",
                plan_ref=None,
                subject="Doctor self-test",
                body="Self-test packet body.",
                facts={},
            )
            recv_inbox, recv_delivered = _role_dirs(tmp_root, "role-receiver")
            _atomic_write_packet(recv_inbox, fname, pkt)

            c2s.write(
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
            )
            notif = json.loads(s2c.readline(timeout=3.0))
            if notif.get("method") != "notifications/claude/channel":
                raise RuntimeError(f"self-test: expected channel notification, got {notif!r}")
            if notif.get("params", {}).get("meta", {}).get("packet_id") != pkt_id:
                raise RuntimeError("self-test: notification packet_id mismatch")
            # At-least-once delivery: the notification goes out first and the
            # move to delivered/ follows immediately; give it a moment.
            moved = False
            for _ in range(300):
                if (recv_delivered / fname).is_file():
                    moved = True
                    break
                time.sleep(0.01)
            if not moved:
                raise RuntimeError("self-test: packet was not moved to delivered/")

            # 3. tools/list
            c2s.write(
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}) + "\n"
            )
            tools_resp = json.loads(s2c.readline(timeout=3.0))
            tools = tools_resp.get("result", {}).get("tools", [])
            if len(tools) != 1 or tools[0].get("name") != "handoff_reply":
                raise RuntimeError(f"self-test: unexpected tools/list response: {tools_resp!r}")

            # 4. tools/call (handoff_reply)
            c2s.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {
                            "name": "handoff_reply",
                            "arguments": {
                                "packet_id": pkt_id,
                                "text": "Self-test reply ok.",
                                "verdict": "pass",
                            },
                        },
                    }
                )
                + "\n"
            )
            call_resp = json.loads(s2c.readline(timeout=3.0))
            if call_resp.get("result", {}).get("isError") is not False:
                raise RuntimeError(f"self-test: handoff_reply failed: {call_resp!r}")
            sender_inbox, _ = _role_dirs(tmp_root, "role-sender")
            if len(_iter_packet_files(sender_inbox)) != 1:
                raise RuntimeError("self-test: reply packet missing from sender inbox/")
        finally:
            c2s.close()
            srv_thread.join(timeout=3.0)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Meta-project handoff relay carrier — the Antigravity push/conv "
            "commands and the Claude Code channel provider (the engine "
            "subcommands live in scripts/handoff_channel.py)."
        )
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_push = sub.add_parser(
        "push",
        help="Sender-side: push a stored packet into an Antigravity role conversation via the agentapi CLI",
    )
    p_push.add_argument("--from-actor", required=True, help="Qualified sender actor_id")
    p_push.add_argument("--role", required=True, help="Role id the packet is addressed to")
    p_push.add_argument("--packet", required=True, help="Packet id (h-...)")
    p_push.add_argument(
        "--conversation",
        default=None,
        help="Existing conversation id; omit to start a new conversation",
    )
    p_push.add_argument(
        "--title",
        default=None,
        help="Optional conversation title passed to agentapi via --title=<v>",
    )
    p_push.add_argument(
        "--model",
        default=None,
        help="Optional model passed to agentapi new-conversation via --model=<v> (new conversations only)",
    )
    p_push.add_argument(
        "--full-body",
        action="store_true",
        help="Include the packet body in the message (opt-in; bounded by the same limit)",
    )
    p_push.add_argument(
        "--timeout-seconds",
        type=int,
        default=AG_DEFAULT_TIMEOUT_SECONDS,
        help=f"Bound on the agentapi call in seconds (default {AG_DEFAULT_TIMEOUT_SECONDS})",
    )
    p_push.add_argument("--repo-root", default=None, help="Repository root path")
    p_push.add_argument("--json", action="store_true", help="Emit JSON output")

    p_conv_create = sub.add_parser(
        "conv-create-idle",
        help="Create an empty idle Antigravity conversation via loopback ConversationService "
        "(idle containers cannot be woken by agent send-message/send_message — use two-phase push)",
        description="Create an empty idle Antigravity conversation via loopback ConversationService. "
        "Idle containers have no user turn and cannot be woken by agent send-message or "
        "send_message (--as-user is sidecar-only); role launches use two-phase push / "
        "agentapi new-conversation.",
    )
    p_conv_create.add_argument("--from-actor", required=True, help="Qualified dispatcher actor_id")
    p_conv_create.add_argument("--title", default=None, help="Conversation title")
    p_conv_create.add_argument("--model", default=None, help="Model alias or model ID")
    p_conv_create.add_argument("--tag", action="append", dest="tags", default=[], help="Conversation tag (repeatable)")
    p_conv_create.add_argument("--project-id", default=None, help="Project ID (defaults to ANTIGRAVITY_PROJECT_ID)")
    p_conv_create.add_argument("--timeout-seconds", type=int, default=AG_DEFAULT_TIMEOUT_SECONDS)
    p_conv_create.add_argument("--repo-root", default=None, help="Repository root path")
    p_conv_create.add_argument("--json", action="store_true", help="Emit JSON output")

    p_conv_status = sub.add_parser(
        "conv-status",
        help="Read runState and annotations via loopback ConversationService/GetConversation",
    )
    p_conv_status.add_argument("--from-actor", required=True, help="Qualified dispatcher actor_id")
    p_conv_status.add_argument("--conversation", required=True, help="Conversation UUID")
    p_conv_status.add_argument("--timeout-seconds", type=int, default=AG_DEFAULT_TIMEOUT_SECONDS)
    p_conv_status.add_argument("--repo-root", default=None, help="Repository root path")
    p_conv_status.add_argument("--json", action="store_true", help="Emit JSON output")

    p_conv_update = sub.add_parser(
        "conv-update",
        help="Update conversation annotations via loopback ConversationService/UpdateConversation",
    )
    p_conv_update.add_argument("--from-actor", required=True, help="Qualified dispatcher actor_id")
    p_conv_update.add_argument("--conversation", required=True, help="Conversation UUID")
    p_conv_update.add_argument("--title", default=None, help="Custom conversation title")
    arch_grp = p_conv_update.add_mutually_exclusive_group()
    arch_grp.add_argument("--archive", action="store_true", help="Archive conversation")
    arch_grp.add_argument("--unarchive", action="store_true", help="Unarchive conversation")
    pin_grp = p_conv_update.add_mutually_exclusive_group()
    pin_grp.add_argument("--pin", action="store_true", help="Pin conversation")
    pin_grp.add_argument("--unpin", action="store_true", help="Unpin conversation")
    p_conv_update.add_argument("--tag", action="append", dest="tags", default=[], help="Replace tags (repeatable)")
    p_conv_update.add_argument("--timeout-seconds", type=int, default=AG_DEFAULT_TIMEOUT_SECONDS)
    p_conv_update.add_argument("--repo-root", default=None, help="Repository root path")
    p_conv_update.add_argument("--json", action="store_true", help="Emit JSON output")

    p_conv_list = sub.add_parser(
        "conv-list",
        help="List conversations via loopback ConversationService/ListConversations",
    )
    p_conv_list.add_argument("--from-actor", required=True, help="Qualified dispatcher actor_id")
    p_conv_list.add_argument("--project-id", default=None, help="Filter by projectId (defaults to ANTIGRAVITY_PROJECT_ID)")
    p_conv_list.add_argument("--all-projects", action="store_true", help="Omit projectId filter")
    p_conv_list.add_argument("--tag", action="append", dest="tags", default=[], help="Filter by tag (repeatable)")
    p_conv_list.add_argument("--include-archived", action="store_true", help="Include archived conversations")
    p_conv_list.add_argument("--page-size", type=int, default=None, help="Page size (1..100)")
    p_conv_list.add_argument("--timeout-seconds", type=int, default=AG_DEFAULT_TIMEOUT_SECONDS)
    p_conv_list.add_argument("--repo-root", default=None, help="Repository root path")
    p_conv_list.add_argument("--json", action="store_true", help="Emit JSON output")

    p_serve = sub.add_parser(
        "serve", help="Run the stdio JSON-RPC 2.0 Claude Code channel provider"
    )
    p_serve.add_argument("--role", required=True, help="Role id whose inbox to watch")
    p_serve.add_argument("--from-actor", required=True, help="Qualified actor_id for replies")
    p_serve.add_argument("--repo-root", default=None, help="Repository root path")
    p_serve.add_argument(
        "--poll-ms",
        type=int,
        default=1000,
        help="Inbox polling interval in milliseconds (default: 1000)",
    )

    sub.add_parser(
        "self-test",
        help="Run the in-process channel protocol self-test (the engine's doctor delegates here)",
    )

    return parser


def _cmd_self_test(args: argparse.Namespace) -> int:
    """The doctor-delegated protocol self-test (W13c): the carrier exercises
    ChannelServer end-to-end in an isolated temp directory; exit 0 = passed."""
    del args
    _run_protocol_self_test()
    print("[OK] protocol self-test passed")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1

    dispatch = {
        "push": _cmd_push,
        "conv-create-idle": _cmd_conv_create_idle,
        "conv-status": _cmd_conv_status,
        "conv-update": _cmd_conv_update,
        "conv-list": _cmd_conv_list,
        "serve": _cmd_serve,
        "self-test": _cmd_self_test,
    }
    try:
        return dispatch[args.command](args)
    except HandoffRelayRefusal as exc:
        envelope = _error_envelope(
            REFUSED_CODE,
            exc.file_ref,
            exc.reason,
            exc.expected,
            exc.actual,
            exc.next_step,
        )
        print(envelope, file=sys.stderr)
        for detail in exc.details:
            print(detail, file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[ERROR] Unexpected relay carrier failure: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
