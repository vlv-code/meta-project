#!/usr/bin/env python3
"""
Handoff Relay Inbox & Policy Engine CLI Utility.
Zero-dependency utility (pure Python 3.10+ standard library).

Provides a transport-independent local inbox of structured Handoff Packets
under ``<repo>/.agents/handoffs/<role_id>/{inbox,delivered}/`` — the relay
policy, gates, packet store, and doctor the carrier adapter
(adapters/relay.py) consumes.

Commands:
    send    Queue a validated handoff packet into a target role's inbox.
    list    List pending (and optionally delivered) packets for a role.
    watch   Receiving-side wake: poll one role's inbox, exit on a new packet.
    read    Print the body of a packet (the whole packet with --json).
    ack     Move a pending packet from inbox/ to delivered/.
    delivered  Sender-side: mark a packet the sender itself delivered.
    doctor  Inspect relay policy, print registration snippet, and self-test.

W13c split (Assignment 62, adjudication h-5e3b45304b2d): the carrier
surface — push, conv-create-idle, conv-status, conv-update, conv-list,
serve — lives in adapters/relay.py (adapter layer) and is never
imported here; the doctor delegates the channel protocol self-test to the
carrier's `self-test` subcommand BY PATH (a subprocess string).

Wave S: ``delivered`` is the sender-side counterpart of ``ack`` for a provider
that pushes the packet text into the receiver's session itself
(``zcode-session``). A packet is sent before it is delivered (at-least-once).

Wave U: the chain protocol (``skills/relay-handoff/references/
chain-protocol.md``). ``send --kind handoff|escalation|rework`` names the kind
of a packet; ``--attempt`` is its fix round inside a budget of three;
``--roster`` names the launched role chats of the task; ``--mode`` is the
interaction mode the recorded dispatcher sets on its first packet. A packet
that names none of them is the Wave S packet. ``read --json`` prints the
whole packet and ``doctor`` states the effective interaction mode.

Fail-closed policy: every command except ``doctor`` requires a valid
``.agents/meta-project.json`` registry with ``scenario.handoff_relay`` set
to ``"enabled"``, valid role identifiers, and (where applicable) an admitted
active actor binding. On refusal, nothing is written and exit code is 2.

Exit codes: 0 ok; 2 refusal; 1 unexpected error.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:  # shared helpers (ADR #22): package-style import
    from scripts._common import (
        DISPATCHER_ROLE_ID,
        VALID_DISPATCHER_BINDINGS,
        VALID_INTERACTION_MODES,
    )
    from scripts._common import _error_envelope
    from scripts._report_intake import find_latest_report
    from scripts.verify_identity import (
        evaluate_actor_admission,
        load_registry,
        resolve_handoff_relay_policy,
        resolve_interaction_mode,
        validate_identity_registry,
    )
except ImportError:  # direct script execution: python scripts/handoff_channel.py
    from _common import (
        DISPATCHER_ROLE_ID,
        VALID_DISPATCHER_BINDINGS,
        VALID_INTERACTION_MODES,
    )
    from _common import _error_envelope
    from _report_intake import find_latest_report
    from verify_identity import (
        evaluate_actor_admission,
        load_registry,
        resolve_handoff_relay_policy,
        resolve_interaction_mode,
        validate_identity_registry,
    )

SCHEMA_VERSION = "1.0.0"
DEFAULT_REGISTRY_REL = Path(".agents/meta-project.json")
HANDOFFS_REL = Path(".agents/handoffs")
REGISTRY_REF = ".agents/meta-project.json"
HANDOFFS_REF = ".agents/handoffs"
REFUSED_CODE = "HANDOFF_RELAY_REFUSED"

ROLE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
FACT_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
PACKET_ID_RE = re.compile(r"^h-[0-9a-f]{12}$")

# Wave S: providers through which the SENDER itself pushes the packet text
# into the receiver's session and then marks the packet delivered. The
# receiver's ``ack`` and the Claude channel server are the other two ways a
# packet reaches ``delivered/``. Lane N1 (Assignment 8) adds the Antigravity
# native carrier through the app's own agentapi CLI.
SENDER_DELIVERY_PROVIDERS = ("zcode-session", "antigravity-agentapi")

# The preconditions each sender provider holds, as data (lane N1, D1): the
# dispatcher binding it requires and the installation harness it requires
# (None = unconstrained). ``_require_provider_allowed`` walks this table, so a
# new provider is a row here, never a pile of new branches.
PROVIDER_PRECONDITIONS: Dict[str, Dict[str, Optional[str]]] = {
    "zcode-session": {"binding": "orchestrator-hosted", "harness": None},
    "antigravity-agentapi": {"binding": "orchestrator-hosted", "harness": "antigravity"},
}

# Wave U: the chain protocol. A verdict allows at most FIX_ROUNDS fix
# rounds; the round after them is an escalation to the intake dispatcher.
PACKET_KINDS = ("handoff", "escalation", "rework")
FIX_ROUNDS = 3
ROSTER_ENTRY_FIELDS = frozenset({"role", "session_id"})

MAX_SUBJECT_LEN = 200
MAX_BODY_LEN = 16384


class HandoffRelayRefusal(Exception):
    """Fail-closed refusal carrying the ADR error envelope fields (exit code 2)."""

    def __init__(
        self,
        file_ref: str,
        reason: str,
        expected: str,
        actual: str,
        next_step: str,
        details: Optional[List[str]] = None,
    ) -> None:
        super().__init__(reason)
        self.file_ref = file_ref
        self.reason = reason
        self.expected = expected
        self.actual = actual
        self.next_step = next_step
        self.details = details or []


# ---------------------------------------------------------------------------
# Repository, registry, and identity helpers
# ---------------------------------------------------------------------------
def resolve_repo_root(explicit: Optional[str]) -> Optional[Path]:
    """Resolve --repo-root or walk upward from cwd for .agents/meta-project.json."""
    if explicit:
        return Path(explicit).resolve()
    current = Path.cwd().resolve()
    while True:
        if (current / DEFAULT_REGISTRY_REL).is_file():
            return current
        if current.parent == current:
            return None
        current = current.parent


def locate_binding(
    registry: Dict[str, Any], actor_id: str
) -> Optional[Tuple[Dict[str, Any], str, str]]:
    """Locate the binding whose actor_id equals `actor_id`.
    Returns (binding, role_id, installation_id) or None."""
    roles = registry.get("roles") or {}
    if not isinstance(roles, dict):
        return None
    for role_id, role_data in roles.items():
        if not isinstance(role_data, dict):
            continue
        bindings = role_data.get("bindings") or {}
        if not isinstance(bindings, dict):
            continue
        for inst_id, binding in bindings.items():
            if isinstance(binding, dict) and binding.get("actor_id") == actor_id:
                return binding, str(role_id), str(inst_id)
    return None


def _require_repo_root(explicit: Optional[str]) -> Path:
    repo_root = resolve_repo_root(explicit)
    if repo_root is None:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            "identity registry is missing or unreadable",
            f"{REGISTRY_REF} at or above the current directory",
            "no .agents/meta-project.json found on the upward walk",
            "run inside the repository or pass --repo-root explicitly",
        )
    return repo_root


def _load_and_validate_registry(repo_root: Path) -> Dict[str, Any]:
    registry, load_error = load_registry(repo_root)
    if load_error or registry is None:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            "identity registry is missing or unreadable",
            f"readable JSON registry at {REGISTRY_REF}",
            load_error or "registry is None",
            "initialize or repair the registry via init-meta-project, then re-run",
        )
    valid, errors = validate_identity_registry(repo_root)
    if not valid:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            "identity registry validation failed",
            "a schema-valid registry in sync with role profiles",
            f"{len(errors)} validation issue(s) detected",
            "repair the registry/profiles per the issues listed below, then re-run",
            details=[f"  * {error}" for error in errors],
        )
    return registry


def _require_relay_enabled(registry: Dict[str, Any]) -> None:
    policy_info = resolve_handoff_relay_policy(registry)
    if policy_info["policy"] != "enabled":
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            "handoff relay is not enabled in the scenario",
            "scenario.handoff_relay == 'enabled'",
            f"policy={policy_info['policy']} (source={policy_info['source']})",
            "set scenario.handoff_relay to 'enabled' in .agents/meta-project.json",
        )


def _require_admitted_actor(
    registry: Dict[str, Any], actor_id: str
) -> Tuple[Dict[str, Any], str, str]:
    actor_clean = actor_id.strip()
    located = locate_binding(registry, actor_clean)
    if located is None:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            "unknown actor_id",
            f"'{actor_clean}' present as a binding in {REGISTRY_REF}",
            f"no roles.<role>.bindings.<installation> entry matches '{actor_clean}'",
            "fix --from-actor or register the binding via manage-meta-project",
        )
    binding, role_id, inst_id = located
    denial = evaluate_actor_admission(registry, dict(binding, installation_id=inst_id))
    if denial:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            denial,
            "an 'active' binding on an 'active' installation",
            f"admission denied for '{actor_clean}'",
            "activate the binding/installation via manage-meta-project, then re-run",
        )
    return binding, role_id, inst_id


def _require_addressed_actor(
    registry: Dict[str, Any], actor_id: str, role_id: str, flag_name: str
) -> Tuple[Dict[str, Any], str, str]:
    """W8.2 (Assignment 46): resolve an actor_id for ADDRESSING — the send's
    ``--to-actor`` (the recipient of the packet) or a receiver command's
    ``--actor`` (the identity the caller declares). The actor must be a
    binding of ``role_id`` on an ACTIVE installation with an ACTIVE binding —
    the same admission the sender's own ``--from-actor`` pays
    (``evaluate_actor_admission``). Fail closed: unknown actor, an actor of
    another role and a not-admitted binding all refuse before anything else
    happens. Returns (binding, role_id, installation_id)."""
    actor_clean = actor_id.strip()
    located = locate_binding(registry, actor_clean)
    if located is None:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            f"unknown actor_id for {flag_name}",
            f"'{actor_clean}' present as a binding in {REGISTRY_REF}",
            f"no roles.<role>.bindings.<installation> entry matches '{actor_clean}'",
            "fix the flag, or register the binding via manage-meta-project",
        )
    binding, bound_role, inst_id = located
    if bound_role != role_id:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            f"{flag_name} names an actor of another role",
            f"a binding of role '{role_id}'",
            f"actor '{actor_clean}' belongs to role '{bound_role}'",
            f"address the actor bound to '{role_id}' (or drop the flag to "
            "keep today's role addressing)",
        )
    denial = evaluate_actor_admission(registry, dict(binding, installation_id=inst_id))
    if denial:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            denial,
            "an 'active' binding on an 'active' installation",
            f"admission denied for '{actor_clean}'",
            "activate the binding/installation via manage-meta-project, then re-run",
        )
    return binding, bound_role, inst_id


def _require_valid_role(
    registry: Dict[str, Any], role_id: str, flag_name: str
) -> str:
    if not role_id or not ROLE_ID_RE.match(role_id):
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            f"invalid role identifier for {flag_name}",
            "role id matching ^[a-z0-9][a-z0-9_-]*$",
            f"{flag_name}={role_id!r}",
            "pass a valid role id declared in .agents/meta-project.json",
        )
    roles = registry.get("roles") or {}
    if role_id not in roles:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            f"unknown role for {flag_name}",
            f"a role key declared under roles in {REGISTRY_REF}",
            f"role '{role_id}' not found in registry",
            "use a registered role id or add the role via manage-meta-project",
        )
    return role_id


def _declared_dispatcher_binding(
    registry: Dict[str, Any], installation_id: str
) -> Tuple[str, str]:
    """Wave S: the dispatcher binding declared on an installation, read the
    way the inspector reads it (inspect_meta_project.resolve_orchestration).
    Returns (binding, source): 'orchestrator-hosted' or 'standalone' with the
    source 'registry' (declared) or 'default' (absent block, explicit null or
    an unsupported value); ('invalid', 'invalid') when the block is not an
    object."""
    installations = registry.get("installations")
    entry = installations.get(installation_id) if isinstance(installations, dict) else None
    block = entry.get("orchestration") if isinstance(entry, dict) else None
    if block is None:
        return "standalone", "default"
    if not isinstance(block, dict):
        return "invalid", "invalid"
    binding = block.get("dispatcher_binding")
    if binding not in VALID_DISPATCHER_BINDINGS:
        return "standalone", "default"
    return binding, "registry"


def _installation_harness(registry: Dict[str, Any], installation_id: str) -> Optional[str]:
    """The ``harness_id`` an installation declares (lane N1); None when the
    installation or the field is absent."""
    installations = registry.get("installations")
    entry = installations.get(installation_id) if isinstance(installations, dict) else None
    harness = entry.get("harness_id") if isinstance(entry, dict) else None
    return harness if isinstance(harness, str) and harness else None


def _require_provider_allowed(
    registry: Dict[str, Any], via: str, from_inst: str
) -> None:
    """A sender-side provider may mark a packet delivered only where its own
    preconditions hold. The preconditions are data (``PROVIDER_PRECONDITIONS``,
    lane N1 D1): the dispatcher binding the provider requires and the
    installation harness it requires (``None`` = unconstrained).
    ``zcode-session`` drives role chats under ``orchestrator-hosted``;
    ``antigravity-agentapi`` drives role conversations through the app's own
    CLI on an Antigravity installation."""
    pre = PROVIDER_PRECONDITIONS.get(via)
    if pre is None:
        return
    required_binding = pre.get("binding")
    if required_binding is not None:
        binding, source = _declared_dispatcher_binding(registry, from_inst)
        if binding != required_binding:
            raise HandoffRelayRefusal(
                REGISTRY_REF,
                f"delivery provider '{via}' requires dispatcher binding "
                f"'{required_binding}'",
                f"installations.{from_inst}.orchestration.dispatcher_binding "
                f"== '{required_binding}'",
                f"binding={binding} (source: {source})",
                "the provider drives role sessions that only manage launches "
                "under that binding; use hook-inbox, or enable the binding "
                "via manage-meta-project",
            )
    required_harness = pre.get("harness")
    if required_harness is not None:
        actual_harness = _installation_harness(registry, from_inst)
        if actual_harness != required_harness:
            raise HandoffRelayRefusal(
                REGISTRY_REF,
                f"delivery provider '{via}' requires an installation on the "
                f"'{required_harness}' harness",
                f"installations.{from_inst}.harness_id == '{required_harness}'",
                f"harness_id={actual_harness!r} (installation {from_inst})",
                "the provider drives that harness's own agent interface; run "
                "the sender on an installation of that harness",
            )


def _validate_skill(repo_root: Path, skill: Optional[str]) -> Optional[str]:
    if skill is None:
        return None
    if (
        not skill
        or "/" in skill
        or "\\" in skill
        or ".." in skill
        or "\x00" in skill
        or skill in (".", "..")
    ):
        raise HandoffRelayRefusal(
            "skills",
            "invalid --skill directory name",
            "an existing skill directory name under skills/ or .agents/skills/",
            f"--skill={skill!r}",
            "pass an existing skill directory name without path separators",
        )
    root = repo_root.resolve()
    candidates = [
        (root / "skills", (root / "skills" / skill).resolve()),
        (root / ".agents" / "skills", (root / ".agents" / "skills" / skill).resolve()),
    ]
    for base, resolved in candidates:
        base_resolved = base.resolve()
        if resolved.parent == base_resolved and resolved.is_dir():
            return skill
    raise HandoffRelayRefusal(
        "skills",
        f"unknown skill '{skill}'",
        "an existing directory under <repo>/skills/ or <repo>/.agents/skills/",
        f"skill directory '{skill}' does not exist",
        "check available skills under skills/ or .agents/skills/ and re-run",
    )


def resolve_authority(registry: Dict[str, Any], plan_ref: Optional[str]) -> str:
    """Derive packet authority from scenario.delegation_level and plan_ref."""
    scenario = registry.get("scenario")
    delegation = scenario.get("delegation_level") if isinstance(scenario, dict) else None
    if delegation == "autonomous":
        return "autonomous"
    if delegation == "controlled":
        return "approved_plan" if plan_ref else "notify_only"
    return "notify_only"


# ---------------------------------------------------------------------------
# Input validation & packet storage helpers
# ---------------------------------------------------------------------------
def _validate_subject(raw: Optional[str]) -> str:
    if raw is None:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--subject is required",
            "single-line text of 1..200 characters",
            "missing --subject",
            "re-run with --subject <text>",
        )
    if "\r" in raw or "\n" in raw or "\x00" in raw:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--subject cannot contain line breaks or null bytes",
            "single-line text of 1..200 characters",
            "--subject contains a line break or null byte",
            "collapse --subject to a single line and re-run",
        )
    text = raw.strip()
    if len(text) < 1 or len(text) > MAX_SUBJECT_LEN:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            f"--subject length must be 1..{MAX_SUBJECT_LEN} characters",
            f"1..{MAX_SUBJECT_LEN} characters",
            f"length {len(text)}",
            f"provide a subject between 1 and {MAX_SUBJECT_LEN} characters",
        )
    return text


def _validate_plan_ref(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    if "\r" in raw or "\n" in raw or "\x00" in raw:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--plan-ref cannot contain line breaks or null bytes",
            "single-line plan reference",
            "--plan-ref contains a line break or null byte",
            "pass a single-line --plan-ref",
        )
    text = raw.strip()
    if not text:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--plan-ref cannot be empty",
            "non-empty plan reference or omit the flag",
            "empty --plan-ref",
            "provide a non-empty --plan-ref or omit it",
        )
    return text


def _normalize_body_text(raw: str, source_ref: str) -> str:
    if "\x00" in raw:
        raise HandoffRelayRefusal(
            source_ref,
            "packet body cannot contain null bytes",
            "UTF-8 text without null bytes",
            "null byte detected in body",
            "remove null bytes from the body and re-run",
        )
    body = raw.replace("\r\n", "\n").replace("\r", "\n")
    if len(body) < 1 or not body.strip():
        raise HandoffRelayRefusal(
            source_ref,
            "packet body cannot be empty",
            f"1..{MAX_BODY_LEN} characters of text",
            "empty body",
            "provide non-empty text via --body or --body-file",
        )
    if len(body) > MAX_BODY_LEN:
        raise HandoffRelayRefusal(
            source_ref,
            f"packet body exceeds {MAX_BODY_LEN} character cap",
            f"1..{MAX_BODY_LEN} characters",
            f"length {len(body)}",
            f"shorten the body to at most {MAX_BODY_LEN} characters",
        )
    return body


def _resolve_body(body_arg: Optional[str], body_file_arg: Optional[str]) -> str:
    if body_arg is not None and body_file_arg is not None:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "specify exactly one of --body or --body-file, not both",
            "either --body or --body-file",
            "both --body and --body-file were provided",
            "drop one of --body or --body-file and re-run",
        )
    if body_arg is None and body_file_arg is None:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "one of --body or --body-file is required",
            "either --body or --body-file",
            "neither --body nor --body-file was provided",
            "re-run with --body <text> or --body-file <path>",
        )
    if body_file_arg is not None:
        path = Path(body_file_arg)
        if not path.is_file():
            raise HandoffRelayRefusal(
                str(body_file_arg),
                "--body-file not found",
                "existing UTF-8 text file",
                f"file does not exist: {body_file_arg}",
                "verify the --body-file path and re-run",
            )
        try:
            with open(path, "r", encoding="utf-8", newline="") as fh:
                raw = fh.read()
        except (OSError, UnicodeDecodeError) as exc:
            raise HandoffRelayRefusal(
                str(body_file_arg),
                "--body-file is not readable UTF-8 text",
                "readable UTF-8 file",
                f"read/decode error: {exc}",
                "ensure the body file is valid UTF-8 and re-run",
            ) from exc
        return _normalize_body_text(raw, str(body_file_arg))
    assert body_arg is not None
    return _normalize_body_text(body_arg, HANDOFFS_REF)


def _parse_facts(facts_arg: Optional[str]) -> Dict[str, str]:
    if facts_arg is None:
        return {}
    raw_text = facts_arg
    is_file = False
    try:
        candidate = Path(facts_arg)
        is_file = candidate.is_file()
    except OSError:
        is_file = False
    if is_file:
        try:
            raw_text = Path(facts_arg).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise HandoffRelayRefusal(
                str(facts_arg),
                "--facts-json file is not readable UTF-8",
                "valid UTF-8 JSON object file",
                f"read/decode error: {exc}",
                "fix the facts file encoding/permissions and re-run",
            ) from exc
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--facts-json is not valid JSON",
            "a JSON object mapping safe keys to scalar values",
            f"JSON decode error: {exc}",
            "pass a valid JSON object string or path to a JSON file",
        ) from exc
    if not isinstance(parsed, dict):
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--facts-json must be a JSON object",
            "a JSON object (dict)",
            f"got {type(parsed).__name__}",
            "pass a JSON object like '{\"key\": \"value\"}'",
        )
    facts: Dict[str, str] = {}
    for key, value in parsed.items():
        if not isinstance(key, str) or not FACT_KEY_RE.match(key):
            raise HandoffRelayRefusal(
                HANDOFFS_REF,
                f"invalid fact key {key!r}",
                "keys matching ^[A-Za-z0-9_.-]+$",
                f"key={key!r}",
                "rename the fact key to use only ASCII letters, digits, '_', '.', '-'",
            )
        if isinstance(value, bool):
            facts[key] = "true" if value else "false"
        elif isinstance(value, str):
            facts[key] = value
        elif isinstance(value, (int, float)):
            if isinstance(value, float) and not math.isfinite(value):
                raise HandoffRelayRefusal(
                    HANDOFFS_REF,
                    f"non-finite numeric fact value for '{key}'",
                    "finite scalar value (string, number, or boolean)",
                    f"{key}={value!r}",
                    "use a finite number or string value",
                )
            facts[key] = str(value)
        else:
            raise HandoffRelayRefusal(
                HANDOFFS_REF,
                f"fact '{key}' must be a scalar value (no nested objects, arrays, or null)",
                "string, number, or boolean",
                f"got {type(value).__name__} for '{key}'",
                "flatten or stringify non-scalar fact values and re-run",
            )
    return facts


def _recorded_dispatcher_actor(
    registry: Dict[str, Any], installation_id: str
) -> Optional[str]:
    """Wave U: the actor the registry binds to the intake dispatcher role on
    an installation by an active binding — the only sender whose ``--mode``
    counts (rule T2: a mode named anywhere else is not a mode switch)."""
    role = (registry.get("roles") or {}).get(DISPATCHER_ROLE_ID)
    bindings = role.get("bindings") if isinstance(role, dict) else None
    binding = bindings.get(installation_id) if isinstance(bindings, dict) else None
    if not isinstance(binding, dict) or binding.get("status") != "active":
        return None
    actor_id = binding.get("actor_id")
    return actor_id if isinstance(actor_id, str) and actor_id else None


def _launch_record(
    repo_root: Path, installation_id: str
) -> Tuple[Optional[Path], Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Wave U: the latest manage report of an installation and its ``launch``
    section — the record of the role chats manage launched. Returns
    (path, report, launch): ``path`` is None without a report, ``report`` is
    None when the latest attempt is unreadable, ``launch`` is None when a
    valid report records no launched role."""
    try:
        report_path, report = find_latest_report(repo_root, installation_id, "manage")
    except (ValueError, OSError):
        return None, None, None
    if report is None:
        return report_path, None, None
    launch = report.get("launch")
    roles = launch.get("roles") if isinstance(launch, dict) else None
    # find_latest_report returns validated reports only: a present launch
    # section has the closed shape of Wave S (dict roles, dict records).
    if not isinstance(roles, dict) or not roles:
        return report_path, report, None
    return report_path, report, launch


def _read_json_document(raw: str, flag: str) -> Any:
    """A JSON argument given inline or as a path to a UTF-8 file."""
    text = raw
    try:
        is_file = Path(raw).is_file()
    except OSError:
        is_file = False
    if is_file:
        try:
            text = Path(raw).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise HandoffRelayRefusal(
                raw,
                f"{flag} file is not readable UTF-8",
                "a UTF-8 JSON file",
                f"read/decode error: {exc}",
                "fix the file encoding/permissions and re-run",
            ) from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            f"{flag} is not valid JSON",
            "a JSON document",
            f"JSON decode error: {exc}",
            f"pass a valid JSON string or a path to a JSON file to {flag}",
        ) from exc


def _require_roster_launched(
    roster: List[Dict[str, str]], repo_root: Path, from_inst: str
) -> None:
    """Every roster entry is a role chat manage launched on the sender's
    installation and names the session its launch recorded (a stale session
    id is refused, never re-pointed)."""
    report_path, report, launch = _launch_record(repo_root, from_inst)
    recorded = launch.get("roles") if launch is not None else None
    if not isinstance(recorded, dict):
        if report_path is None:
            actual = f"no manage report for installation {from_inst}"
        elif report is None:
            actual = f"the latest manage report is unreadable: {report_path}"
        else:
            actual = "the latest manage report records no launch"
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--roster needs a manage report with a launch record",
            f"a manage report of installation {from_inst} with launch.roles",
            actual,
            "launch the role chats via manage-meta-project, then re-run",
        )
    for entry in roster:
        record = recorded.get(entry["role"])
        session_id = record.get("session_id") if isinstance(record, dict) else None
        if not session_id or session_id != entry["session_id"]:
            raise HandoffRelayRefusal(
                HANDOFFS_REF,
                "--roster session id differs from the launch record",
                f"the session id launch.roles.{entry['role']}.session_id records",
                f"role '{entry['role']}' recorded {session_id!r}, "
                f"roster names {entry['session_id']!r}",
                "copy the roster from the latest manage report; a stale chat "
                "is relaunched by relaunch-team, never re-pointed by hand",
            )


def _parse_roster(
    roster_arg: Optional[str],
    registry: Dict[str, Any],
    repo_root: Path,
    from_inst: str,
) -> Optional[List[Dict[str, str]]]:
    """Wave U: ``--roster`` — the role chats of a task under ``chain``, the
    peers a role may send to. Each entry is a registered, launched role."""
    if roster_arg is None:
        return None
    parsed = _read_json_document(roster_arg, "--roster")
    if not isinstance(parsed, list) or not parsed:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--roster must be a non-empty JSON array of {role, session_id} objects",
            'a non-empty JSON array like [{"role": "...", "session_id": "..."}]',
            f"got {type(parsed).__name__}"
            + (" without entries" if isinstance(parsed, list) else ""),
            "pass the roster inline or as a path to a JSON file",
        )
    roster: List[Dict[str, str]] = []
    for index, entry in enumerate(parsed):
        if (
            not isinstance(entry, dict)
            or set(entry) != ROSTER_ENTRY_FIELDS
            or not all(isinstance(entry[field], str) for field in ROSTER_ENTRY_FIELDS)
        ):
            raise HandoffRelayRefusal(
                HANDOFFS_REF,
                f"--roster entry {index} must be an object with exactly the keys "
                "role and session_id, both strings",
                '{"role": "<role id>", "session_id": "<session id>"}',
                f"entry {index} = {json.dumps(entry, ensure_ascii=False)}",
                "drop every other key and give both values as strings",
            )
        role_id = _require_valid_role(registry, entry["role"], f"--roster entry {index}")
        if any(item["role"] == role_id for item in roster):
            raise HandoffRelayRefusal(
                HANDOFFS_REF,
                f"--roster names role '{role_id}' twice",
                "every role once",
                f"entry {index} repeats '{role_id}'",
                "keep one entry per role chat",
            )
        roster.append({"role": role_id, "session_id": entry["session_id"]})
    _require_roster_launched(roster, repo_root, from_inst)
    return roster


def _parse_attempt(attempt_arg: Optional[str], kind: str) -> Optional[int]:
    """Wave U: ``--attempt`` — the fix round a packet belongs to. The first
    packet of a task is no fix round, so the flag is refused on a handoff.
    A rework carries its round and stays inside FIX_ROUNDS; an escalation
    reports the round after the budget, so it carries any round from one."""
    if attempt_arg is None:
        if kind == "rework":
            raise HandoffRelayRefusal(
                HANDOFFS_REF,
                "--kind rework requires --attempt",
                f"--attempt 1..{FIX_ROUNDS}",
                "no --attempt on a rework",
                "name the fix round the rework belongs to",
            )
        return None
    if kind == "handoff":
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--attempt rides a rework or an escalation",
            "no --attempt on a handoff",
            f"--attempt={attempt_arg!r} on a handoff",
            "drop --attempt: the first packet of a task is not a fix round",
        )
    text = attempt_arg.strip()
    if not re.fullmatch(r"[0-9]+", text) or int(text) < 1:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--attempt must be a positive integer",
            "a positive integer",
            f"--attempt={attempt_arg!r}",
            "pass the fix round as 1, 2, 3, ...",
        )
    attempt = int(text)
    if attempt > FIX_ROUNDS and kind != "escalation":
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            f"--attempt exceeds the fix budget of {FIX_ROUNDS} rounds",
            f"--attempt 1..{FIX_ROUNDS} on a {kind} packet",
            f"--attempt={attempt} on a {kind} packet",
            f"stop reworking: send an escalation to {DISPATCHER_ROLE_ID} "
            f"--kind escalation --attempt {attempt}",
        )
    return attempt


def _parse_mode(
    mode_arg: Optional[str],
    kind: str,
    registry: Dict[str, Any],
    from_role: str,
    from_actor: str,
    from_inst: str,
    roster: Optional[List[Dict[str, str]]],
) -> Optional[str]:
    """Wave U: ``--mode`` — the interaction mode of a task. Only the actor
    the registry binds to the intake dispatcher on the sender's installation
    may set it (rule T2), on a handoff packet only, and ``chain`` only where
    it can run: the ``orchestrator-hosted`` binding (the relay is already
    required) and a roster of launched peers (rule T3)."""
    if mode_arg is None:
        return None
    if kind != "handoff":
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--mode rides a handoff packet",
            "--mode on --kind handoff only",
            f"--kind {kind}",
            "drop --mode: the mode is set once, by the dispatcher's first packet",
        )
    recorded = _recorded_dispatcher_actor(registry, from_inst)
    if recorded != from_actor:
        raise HandoffRelayRefusal(
            REGISTRY_REF,
            "--mode is admitted from the recorded dispatcher only",
            f"the actor bound to {DISPATCHER_ROLE_ID} on installation {from_inst}",
            f"sender {from_actor} (role '{from_role}')"
            + ("" if recorded else f"; {DISPATCHER_ROLE_ID} has no active binding there"),
            "drop --mode: a role reads the mode of a task from the dispatcher's "
            "first packet; a mode named anywhere else is not a mode switch",
        )
    if mode_arg == "chain":
        binding, source = _declared_dispatcher_binding(registry, from_inst)
        if binding != "orchestrator-hosted":
            raise HandoffRelayRefusal(
                REGISTRY_REF,
                "--mode chain requires dispatcher binding 'orchestrator-hosted'",
                f"installations.{from_inst}.orchestration.dispatcher_binding "
                "== 'orchestrator-hosted'",
                f"binding={binding} (source: {source})",
                "send the task as --mode route, or enable the binding via "
                "manage-meta-project",
            )
        if not roster:
            raise HandoffRelayRefusal(
                HANDOFFS_REF,
                "--mode chain requires --roster",
                "the launched role chats of the task",
                "no --roster on a chain packet",
                "pass --roster with the role chats of the task",
            )
    return mode_arg


def _generate_packet_id() -> str:
    return f"h-{secrets.token_hex(6)}"


def _build_packet(
    *,
    kind: str,
    packet_id: str,
    in_reply_to: Optional[str],
    from_role: str,
    from_actor: str,
    from_installation: str,
    to_role: str,
    to_actor: Optional[str] = None,
    to_installation: Optional[str] = None,
    skill: Optional[str],
    authority: str,
    plan_ref: Optional[str],
    subject: str,
    body: str,
    facts: Dict[str, str],
    now: Optional[datetime.datetime] = None,
    roster: Optional[List[Dict[str, str]]] = None,
    attempt: Optional[int] = None,
    mode: Optional[str] = None,
) -> Tuple[Dict[str, Any], str]:
    """The packet and its file name. The Wave U fields (``roster``,
    ``attempt``, ``mode``) and the W8.2 addressing (``to_actor``,
    ``to_installation``) are written only when supplied: a packet that
    names none of them is the Wave S packet, key for key."""
    ts = now if now is not None else datetime.datetime.now(datetime.timezone.utc)
    created_at = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    file_prefix = ts.strftime("%Y%m%dT%H%M%SZ")
    filename = f"{file_prefix}-{packet_id}.json"
    # W8.2: the addressing is additive INSIDE `to` — the mirror of the
    # `from` side. A packet that names no recipient actor keeps the
    # unaddressed shape, key for key: the single-installation bytes and the
    # live relay's shared view are untouched, and old packets (no
    # `to.actor_id`) stay readable by every identity of the role.
    to: Dict[str, Any] = {"role": to_role}
    if to_actor is not None:
        to["actor_id"] = to_actor
        to["installation"] = to_installation
    packet: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "kind": kind,
        "packet_id": packet_id,
        "in_reply_to": in_reply_to,
        "from": {
            "role": from_role,
            "actor_id": from_actor,
            "installation": from_installation,
        },
        "to": to,
        "skill": skill,
        "authority": authority,
        "plan_ref": plan_ref,
        "subject": subject,
        "body": body,
        "facts": facts,
        "created_at": created_at,
    }
    if mode is not None:
        packet["mode"] = mode
    if attempt is not None:
        packet["attempt"] = attempt
    if roster is not None:
        packet["roster"] = roster
    return packet, filename


def _role_dirs(repo_root: Path, role_id: str) -> Tuple[Path, Path]:
    role_root = repo_root / HANDOFFS_REL / role_id
    return role_root / "inbox", role_root / "delivered"


def _atomic_write_text(target: Path, text: str, *, suffix: str = ".tmp") -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=str(target.parent),
            prefix=".tmp-",
            suffix=suffix,
            delete=False,
        ) as fh:
            tmp_path = fh.name
            fh.write(text)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return target


def _atomic_write_packet(inbox_dir: Path, filename: str, packet: Dict[str, Any]) -> Path:
    serialized = json.dumps(packet, indent=2, ensure_ascii=False) + "\n"
    return _atomic_write_text(inbox_dir / filename, serialized, suffix=".json")


def _iter_packet_files(directory: Path) -> List[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        (
            p
            for p in directory.iterdir()
            if p.is_file() and p.suffix == ".json" and not p.name.startswith(".")
        ),
        key=lambda p: p.name,
    )


def _read_packet_file(path: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def _find_packet(
    directory: Path, packet_id: str
) -> Optional[Tuple[Path, Dict[str, Any]]]:
    for path in _iter_packet_files(directory):
        pkt = _read_packet_file(path)
        if pkt is not None and pkt.get("packet_id") == packet_id:
            return path, pkt
    return None


def _addressed_to_other(packet: Dict[str, Any], actor_id: str) -> Optional[str]:
    """W8.2: the actor a packet is addressed to when it names one other than
    ``actor_id``. ``None`` when the packet carries no recipient actor_id —
    the legacy/unaddressed shape, readable and takeable by every identity of
    the role exactly as today — or when it names ``actor_id`` itself."""
    to = packet.get("to")
    if not isinstance(to, dict):
        return None
    recipient = to.get("actor_id")
    if isinstance(recipient, str) and recipient and recipient != actor_id:
        return recipient
    return None


def _require_receiver_identity(
    args: argparse.Namespace, registry: Dict[str, Any], role_id: str
) -> Optional[str]:
    """The declared receiver identity (``--actor``) resolved and admitted —
    fail closed on unknown / another-role / not-admitted (``_require_addressed_
    actor``). ``None`` when no identity is declared: every receiver command
    keeps today's surface and semantics for a caller that names no identity.
    """
    raw = (getattr(args, "actor", None) or "").strip()
    if not raw:
        return None
    _require_addressed_actor(registry, raw, role_id, "--actor")
    return raw


# ---------------------------------------------------------------------------
# Subcommand: send / list / read / ack
# ---------------------------------------------------------------------------
# W8 lane B (Assignment 49, W8.4): the one-task-in-flight send advisory.
# The discipline's rows live in the ledger (.agents/project_knowledge/
# tasks.md); its glyph grammar carries [>] in-flight, [?] probe, [ ] planned
# and [x] closed. The advisory maps the grammar's OPEN glyphs — the Q8
# intent clause of the adjudication maps the third ([ ]) — and never a
# closed row. An Assignment row belongs to the dispatcher (opened by the
# intake dispatcher alone) and never fires the advisory of a send to a role.
_LEDGER_REL = ".agents/project_knowledge/tasks.md"
_OPEN_ROW_RE = re.compile(r"^-\s*\[(?:[>]|\?|\s)\]")
_ASSIGNMENT_RE = re.compile(r"\]\s+\*\*Assignment\s+\d")


def _target_open_rows(repo_root: Path, role_id: str) -> List[str]:
    """The target role's open ledger rows — the one-task-in-flight advisory.

    Best-effort and fail-open by contract: an absent, unreadable or
    undecodable ledger yields no rows (a check must never break the send it
    annotates), and the caller's rc, write and output shapes never depend on
    the result. A row matches when it opens with an open glyph at column 0
    (indented grammar examples are body text), carries the target role's
    author bracket (``::<role_id> @ `` — the role is the last part of every
    actor id, so the marker is installation-agnostic: both installations of
    a role share the one ledger) and is not an Assignment row. Ledger order
    is kept; both row formats match (``- [>] [actor @ ts] Step N:`` and
    ``- [?] PROBE: [actor @ ts] …``), because the marker is a substring of
    either.
    """
    try:
        text = (repo_root / _LEDGER_REL).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    marker = f"::{role_id} @ "
    rows: List[str] = []
    for line in text.splitlines():
        if not _OPEN_ROW_RE.match(line):
            continue
        if marker not in line:
            continue
        if _ASSIGNMENT_RE.search(line):
            continue
        rows.append(line)
    return rows


def _cmd_send(args: argparse.Namespace) -> int:
    repo_root = _require_repo_root(args.repo_root)
    registry = _load_and_validate_registry(repo_root)
    _require_relay_enabled(registry)
    _, from_role, from_inst = _require_admitted_actor(registry, args.from_actor)
    to_role = _require_valid_role(registry, args.to_role, "--to-role")
    # W8.2 (Assignment 46): --to-actor addresses the packet to ONE
    # installation of the target role and records the full recipient
    # actor_id in it — the mirror of the `from` side. Resolution is
    # fail-closed against the registry (unknown actor, another role's actor,
    # a not-admitted binding: all refuse before any read, lock or write).
    # Without the flag the packet keeps today's role addressing key for
    # key: the single-installation case and the live relay's shared view of
    # two active installations are byte-compatible (the Wave U precedent —
    # the field lands only when supplied). An automatic pick between two
    # active recipients is deliberately NOT performed: every role of a live
    # registry is bound on every active installation, so a silent choice
    # would reroute live traffic to an arbitrary installation.
    to_actor: Optional[str] = None
    to_installation: Optional[str] = None
    raw_to_actor = (getattr(args, "to_actor", None) or "").strip()
    if raw_to_actor:
        _addr_binding, _addr_role, to_installation = _require_addressed_actor(
            registry, raw_to_actor, to_role, "--to-actor"
        )
        to_actor = raw_to_actor
    skill = _validate_skill(repo_root, args.skill)
    subject = _validate_subject(args.subject)
    body = _resolve_body(args.body, args.body_file)
    facts = _parse_facts(args.facts_json)
    plan_ref = _validate_plan_ref(args.plan_ref)

    # Wave U: kind, roster, attempt and mode of a packet (chain-protocol.md).
    kind = args.kind
    roster = None
    if kind == "escalation":
        if to_role != DISPATCHER_ROLE_ID:
            raise HandoffRelayRefusal(
                HANDOFFS_REF,
                "--kind escalation addresses the intake dispatcher only",
                f"--to-role {DISPATCHER_ROLE_ID}",
                f"--to-role {to_role}",
                f"address the escalation to {DISPATCHER_ROLE_ID}, or send a "
                "--kind handoff",
            )
        if args.roster is not None:
            raise HandoffRelayRefusal(
                HANDOFFS_REF,
                "--kind escalation carries no roster",
                "no --roster on an escalation",
                "--roster given",
                "drop --roster: the escalation reaches the dispatcher's own chat",
            )
    else:
        roster = _parse_roster(args.roster, registry, repo_root, from_inst)
        if roster is not None and to_role not in {entry["role"] for entry in roster}:
            raise HandoffRelayRefusal(
                HANDOFFS_REF,
                "--to-role is not a member of --roster",
                "the target role named by one --roster entry",
                f"--to-role {to_role}",
                "add the target's launch record to --roster, or send to a "
                "member role",
            )
    attempt = _parse_attempt(args.attempt, kind)
    if kind == "rework" and from_role != DISPATCHER_ROLE_ID and roster is None:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "--kind rework from a role that is not the dispatcher requires --roster",
            "--roster naming the launched role chats of the task",
            "no --roster on a rework between roles",
            "pass --roster: a role sends only to its roster peers",
        )
    mode = _parse_mode(
        args.mode, kind, registry, from_role, args.from_actor.strip(), from_inst, roster
    )
    # An escalation is a stop signal: it never carries execute authority.
    authority = (
        "notify_only" if kind == "escalation" else resolve_authority(registry, plan_ref)
    )

    packet_id = _generate_packet_id()
    packet, filename = _build_packet(
        kind=kind,
        packet_id=packet_id,
        in_reply_to=None,
        from_role=from_role,
        from_actor=args.from_actor.strip(),
        from_installation=from_inst,
        to_role=to_role,
        to_actor=to_actor,
        to_installation=to_installation,
        skill=skill,
        authority=authority,
        plan_ref=plan_ref,
        subject=subject,
        body=body,
        facts=facts,
        roster=roster,
        attempt=attempt,
        mode=mode,
    )
    inbox_dir, _ = _role_dirs(repo_root, to_role)
    target_path = inbox_dir / filename

    if args.dry_run:
        if args.json:
            dry_result: Dict[str, Any] = {
                "ok": True,
                "dry_run": True,
                "packet_id": packet_id,
                "path": str(target_path),
                "authority": authority,
                "to_role": to_role,
                "kind": kind,
                "packet": packet,
            }
            if to_actor is not None:
                # W8.2: additive — the unaddressed dry-run output is today's.
                dry_result["to_actor"] = to_actor
                dry_result["to_installation"] = to_installation
            print(json.dumps(dry_result, ensure_ascii=False))
        else:
            print(f"[DRY-RUN] Target path: {target_path}")
            print(json.dumps(packet, indent=2, ensure_ascii=False))
        return 0

    written_path = _atomic_write_packet(inbox_dir, filename, packet)
    # W8 lane B (Assignment 49, W8.4): the one-task-in-flight advisory rides
    # AFTER the write — the packet is queued either way, and what the
    # dispatcher sees it resolves before the push. Present-only-when-it-fires
    # (the W8.2 precedent), rc-neutral, fail-open: an absent or unreadable
    # ledger yields no advisory, never a broken send. A dry run never advises
    # (the packet is not written; its envelope stays today's).
    open_rows = _target_open_rows(repo_root, to_role)
    if args.json:
        result: Dict[str, Any] = {
            "ok": True,
            "packet_id": packet_id,
            "path": str(written_path),
            "authority": authority,
            "to_role": to_role,
            "kind": kind,
        }
        if to_actor is not None:
            # W8.2: additive — the unaddressed send result is today's.
            result["to_actor"] = to_actor
            result["to_installation"] = to_installation
        if mode is not None:
            result["mode"] = mode
        if attempt is not None:
            result["attempt"] = attempt
        if open_rows:
            # W8.4: additive — the clean send result stays byte-identical.
            result["target_open_rows"] = open_rows
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(
            f"[OK] Packet {packet_id} queued for {to_role} ({authority}): {written_path}"
        )
        if open_rows:
            print(
                f"[ADVISORY] target {to_role} holds {len(open_rows)} open ledger "
                f"row(s) in {_LEDGER_REL} - the one-task-in-flight check; "
                "resolve before the push",
                file=sys.stderr,
            )
    return 0


def _format_list_line(packet: Dict[str, Any], delivered: bool) -> str:
    packet_id = str(packet.get("packet_id") or "-")
    kind = str(packet.get("kind") or "-")
    from_info = packet.get("from")
    from_role = str(from_info.get("role") or "-") if isinstance(from_info, dict) else "-"
    skill = packet.get("skill")
    skill_str = str(skill) if skill else "-"
    authority = str(packet.get("authority") or "-")
    subject = str(packet.get("subject") or "")
    line = f"{packet_id}  {kind}  {from_role}  {skill_str}  {authority}  {subject}"
    if delivered:
        line += "  [delivered]"
    return line


def _cmd_list(args: argparse.Namespace) -> int:
    repo_root = _require_repo_root(args.repo_root)
    registry = _load_and_validate_registry(repo_root)
    _require_relay_enabled(registry)
    role_id = _require_valid_role(registry, args.role, "--role")

    inbox_dir, delivered_dir = _role_dirs(repo_root, role_id)
    entries: List[Tuple[Dict[str, Any], bool]] = []
    for path in _iter_packet_files(inbox_dir):
        pkt = _read_packet_file(path)
        if pkt is not None:
            entries.append((pkt, False))
    if args.include_delivered:
        for path in _iter_packet_files(delivered_dir):
            pkt = _read_packet_file(path)
            if pkt is not None:
                entries.append((pkt, True))

    if args.json:
        print(json.dumps([pkt for pkt, _ in entries], ensure_ascii=False))
    else:
        for pkt, is_delivered in entries:
            print(_format_list_line(pkt, is_delivered))
    return 0


def _watch_summary_entry(pkt: Dict[str, Any]) -> Dict[str, Any]:
    """A24 (packet h-61282833e503): the compact metadata-only notification
    entry for automated watch consumers. Exactly the agreed set - packet_id,
    kind, from.role, authority, subject, in_reply_to, created_at, body_chars
    and attempt when present - and NEVER body, facts or roster. The envelope
    around it, the default --json payload, the text mode and every timing
    rule stay untouched."""
    entry: Dict[str, Any] = {
        "packet_id": pkt.get("packet_id"),
        "kind": pkt.get("kind"),
        "from": {"role": (pkt.get("from") or {}).get("role")},
        "authority": pkt.get("authority"),
        "subject": pkt.get("subject"),
        "in_reply_to": pkt.get("in_reply_to"),
        "created_at": pkt.get("created_at"),
        "body_chars": len(str(pkt.get("body") or "")),
    }
    if "attempt" in pkt:
        entry["attempt"] = pkt["attempt"]
    return entry


def _cmd_watch(args: argparse.Namespace) -> int:
    """The receiving-side wake (packet h-9e4356c41ae9, Lane W): poll one
    role's inbox and exit on the first new packet (or --expect N).

    READ-ONLY: the only file operations are the tolerant inbox listing and
    reads every other receiver command uses; watch writes nothing, so the
    tree is byte-identical around a run. The compact line (packet id |
    kind | subject | body chars) and the [WATCH] summary are the ad-hoc
    watcher's documented shape; --known-ids carries the ack-hygiene restart
    rule (the ids already read, so a restart never false-triggers on them).
    Without --timeout-minutes the watch runs until a packet arrives or the
    caller kills it — the discipline lives in dispatcher-loop.md.

    A22 timing contract (packet h-8248176279d2): the sleep never overshoots
    the remaining budget; the deadline is checked BEFORE every re-poll, so a
    packet that arrived after the budget was spent stays for the next
    invocation; a zero budget is one immediate poll of what is already
    there; and a partial --expect issuance is reported as such, never as
    "no new packet(s)". Exit codes, the JSON keys and the text shapes are
    unchanged."""
    repo_root = _require_repo_root(args.repo_root)
    registry = _load_and_validate_registry(repo_root)
    _require_relay_enabled(registry)
    role_id = _require_valid_role(registry, args.role, "--role")
    # W8.2: the declared receiver identity (--actor) — the poll skips the
    # packets addressed to another installation of this role, and the
    # pending count becomes this watcher's own view. No identity keeps
    # today's surface and today's count.
    actor = _require_receiver_identity(args, registry, role_id)
    inbox_dir, _ = _role_dirs(repo_root, role_id)

    known: set = set()
    raw_known = getattr(args, "known_ids", None)
    if raw_known:
        known = {
            part.strip() for part in str(raw_known).split(",") if part.strip()
        }
    expect = max(1, int(getattr(args, "expect", 1) or 1))
    interval = max(0.05, float(getattr(args, "interval_seconds", 20)))
    timeout_minutes = getattr(args, "timeout_minutes", None)
    deadline = (
        time.monotonic() + float(timeout_minutes) * 60.0
        if timeout_minutes is not None
        else None
    )

    def _poll() -> Tuple[List[Dict[str, Any]], int]:
        pending_total = 0
        new: List[Dict[str, Any]] = []
        for path in _iter_packet_files(inbox_dir):
            pkt = _read_packet_file(path)
            if pkt is None:
                # The pending count precedes the read today (a file a
                # concurrent ack moved mid-list still counted); it stays.
                pending_total += 1
                continue
            if actor is not None and _addressed_to_other(pkt, actor) is not None:
                # W8.2: addressed to another installation of this role —
                # not this watcher's pending, never this watcher's new.
                continue
            pending_total += 1
            pid = str(pkt.get("packet_id") or "")
            if pid and pid in known:
                continue
            new.append(pkt)
        return new, pending_total

    first_poll = True
    timed_out = False
    new: List[Dict[str, Any]] = []
    pending_total = 0
    while True:
        # A22 defect 2: the deadline is checked BEFORE the re-poll - a packet
        # that arrived after the budget was spent is late and stays for the
        # next invocation. The first poll always runs: a zero budget is one
        # immediate poll of what is already there.
        if not first_poll and deadline is not None and time.monotonic() >= deadline:
            timed_out = True
            break
        new, pending_total = _poll()
        first_poll = False
        if len(new) >= expect:
            break
        if deadline is None:
            time.sleep(interval)
            continue
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            break
        # A22 defect 1: the sleep never overshoots the remaining budget.
        time.sleep(min(interval, remaining))

    if args.json:
        entries = new
        if getattr(args, "summary_only", False):
            # A24: the metadata-only reduction - the envelope keys and
            # values are the locked ones, only new[] shrinks.
            entries = [_watch_summary_entry(pkt) for pkt in new]
        print(json.dumps({
            "role": role_id,
            "new": entries,
            "pending_total": pending_total,
            "timed_out": timed_out,
            "expect": expect,
            "known_ids_filtered": len(known),
        }, ensure_ascii=False))
        return 0
    for pkt in new:
        pid = str(pkt.get("packet_id") or "-")
        kind = str(pkt.get("kind") or "-")
        subject = str(pkt.get("subject") or "")
        body_chars = len(str(pkt.get("body") or ""))
        print(f"{pid} | {kind} | {subject} | {body_chars}")
    if timed_out:
        if new:
            # A22 defect 3: a partial issuance is reported as such, never as
            # "no new packet(s)"; the packets stay in the inbox (read-only).
            print(
                f"[WATCH] timed out after {timeout_minutes} minute(s): received "
                f"{len(new)} of {expect} expected packet(s) for {role_id} "
                f"(inbox pending: {pending_total}); the packet(s) stay in the "
                f"inbox - ack first, then restart watch (dispatcher-loop.md)"
            )
        else:
            print(
                f"[WATCH] timed out after {timeout_minutes} minute(s): no new "
                f"packet(s) for {role_id} (inbox pending: {pending_total})"
            )
    else:
        print(
            f"[WATCH] {len(new)} new packet(s) for {role_id}; inbox "
            f"pending: {pending_total}; ack first, then restart watch "
            f"(dispatcher-loop.md)"
        )
    return 0


def _cmd_read(args: argparse.Namespace) -> int:
    repo_root = _require_repo_root(args.repo_root)
    registry = _load_and_validate_registry(repo_root)
    _require_relay_enabled(registry)
    role_id = _require_valid_role(registry, args.role, "--role")
    packet_id = (args.packet or "").strip()

    # W8.2: the declared receiver identity (--actor), resolved and admitted
    # before anything is read; no identity keeps today's surface.
    actor = _require_receiver_identity(args, registry, role_id)

    out_raw = getattr(args, "out", None)
    path_only = bool(getattr(args, "path_only", False))
    if out_raw is not None and path_only:
        raise HandoffRelayRefusal(
            f"{HANDOFFS_REF}/{role_id}",
            "--out cannot be combined with --path-only",
            "at most one of --out or --path-only",
            "both --out and --path-only were specified",
            "choose --path-only to print the packet path or --out <path> to write the content",
        )

    inbox_dir, delivered_dir = _role_dirs(repo_root, role_id)
    found = _find_packet(inbox_dir, packet_id) or _find_packet(delivered_dir, packet_id)
    if found is None:
        raise HandoffRelayRefusal(
            f"{HANDOFFS_REF}/{role_id}",
            f"unknown packet '{packet_id}'",
            f"a packet with packet_id '{packet_id}' in inbox/ or delivered/",
            "packet not found",
            "run 'list --include-delivered' to inspect available packet ids",
        )
    src_path, packet = found
    # W8.2: the addressing follows the packet — inbox or delivered alike, a
    # packet addressed to another installation is not this identity's to
    # read. An unaddressed (legacy) packet stays readable by every identity.
    if actor is not None:
        addressed = _addressed_to_other(packet, actor)
        if addressed is not None:
            raise HandoffRelayRefusal(
                f"{HANDOFFS_REF}/{role_id}",
                f"packet '{packet_id}' is addressed to '{addressed}', not to '{actor}'",
                f"the packet addressed to '{actor}' (or carrying no recipient actor_id)",
                f"to.actor_id '{addressed}'",
                "only the addressed installation may take this packet; run "
                "'list --include-delivered' to inspect available packet ids",
            )
    if path_only:
        print(str(src_path.resolve()))
        return 0
    if args.json:
        # Wave U: the whole packet — the roster, the attempt and the mode a
        # role reads from the envelope before it acts on the body.
        content = json.dumps(packet, indent=2, ensure_ascii=False) + "\n"
    else:
        body = str(packet.get("body") or "")
        content = body if body.endswith("\n") else body + "\n"

    if out_raw is not None:
        out_clean = out_raw.strip()
        if not out_clean:
            raise HandoffRelayRefusal(
                f"{HANDOFFS_REF}/{role_id}",
                "--out requires a non-empty file path",
                "a target file path inside the workspace or temp directory",
                "empty --out path",
                "pass a valid path to --out",
            )
        raw_path = Path(out_clean)
        if raw_path.is_symlink():
            raise HandoffRelayRefusal(
                f"{HANDOFFS_REF}/{role_id}",
                "--out refuses symbolic link targets",
                "a regular file path inside the workspace or temp directory",
                str(raw_path),
                "pass a non-symlink path inside the workspace or temp directory",
            )
        out_path = raw_path.resolve()
        temp_root = Path(tempfile.gettempdir()).resolve()
        repo_resolved = repo_root.resolve()
        if not (out_path.is_relative_to(repo_resolved) or out_path.is_relative_to(temp_root)):
            raise HandoffRelayRefusal(
                f"{HANDOFFS_REF}/{role_id}",
                "--out target path escapes the allowed workspace and temp directories",
                f"a path under '{repo_resolved}' or '{temp_root}'",
                str(out_path),
                "write the packet output inside the repository or temp directory",
            )
        written = _atomic_write_text(out_path, content, suffix=".txt")
        print(f"[OK] Packet {packet_id} written to {written}")
        return 0

    sys.stdout.write(content)
    return 0


def _cmd_ack(args: argparse.Namespace) -> int:
    repo_root = _require_repo_root(args.repo_root)
    registry = _load_and_validate_registry(repo_root)
    _require_relay_enabled(registry)
    role_id = _require_valid_role(registry, args.role, "--role")
    packet_id = (args.packet or "").strip()

    # W8.2: the declared receiver identity (--actor), resolved and admitted
    # before the store is touched; no identity keeps today's surface.
    actor = _require_receiver_identity(args, registry, role_id)

    inbox_dir, delivered_dir = _role_dirs(repo_root, role_id)
    found_pending = _find_packet(inbox_dir, packet_id)
    if found_pending is None:
        found_delivered = _find_packet(delivered_dir, packet_id)
        if found_delivered is not None:
            raise HandoffRelayRefusal(
                f"{HANDOFFS_REF}/{role_id}/delivered",
                f"packet '{packet_id}' is not pending (already delivered)",
                f"a pending packet '{packet_id}' in inbox/",
                "packet is already in delivered/",
                "no further ack is needed",
            )
        raise HandoffRelayRefusal(
            f"{HANDOFFS_REF}/{role_id}/inbox",
            f"unknown packet '{packet_id}'",
            f"a pending packet '{packet_id}' in inbox/",
            "packet not found",
            "run 'list' to see pending packet ids",
        )
    src_path, _ = found_pending
    # W8.2: the store enforces the addressing — a packet addressed to
    # another installation is not this identity's to take, and the refusal
    # leaves it pending (no partial move). Clause 3: the packet id and the
    # intake state were verified above (unknown / not pending refuse loud).
    if actor is not None:
        addressed = _addressed_to_other(found_pending[1], actor)
        if addressed is not None:
            raise HandoffRelayRefusal(
                f"{HANDOFFS_REF}/{role_id}",
                f"packet '{packet_id}' is addressed to '{addressed}', not to '{actor}'",
                f"the packet addressed to '{actor}' (or carrying no recipient actor_id)",
                f"to.actor_id '{addressed}'",
                "only the addressed installation may take this packet; the "
                "packet stays pending in the inbox",
            )
    delivered_dir.mkdir(parents=True, exist_ok=True)
    dest_path = delivered_dir / src_path.name
    os.replace(src_path, dest_path)
    print(f"[OK] Packet {packet_id} acknowledged: {dest_path}")
    return 0


def _cmd_delivered(args: argparse.Namespace) -> int:
    """Wave S: the sender marks its own packet delivered after a sender-side
    provider pushed the text into the receiver's session. Same gates as
    ``send``; the packet file moves unchanged."""
    repo_root = _require_repo_root(args.repo_root)
    registry = _load_and_validate_registry(repo_root)
    _require_relay_enabled(registry)
    actor_id = args.from_actor.strip()
    _, _, from_inst = _require_admitted_actor(registry, actor_id)
    role_id = _require_valid_role(registry, args.role, "--role")

    via = (args.via or "").strip()
    if via not in SENDER_DELIVERY_PROVIDERS:
        raise HandoffRelayRefusal(
            HANDOFFS_REF,
            "unsupported delivery provider for --via",
            "one of: " + ", ".join(SENDER_DELIVERY_PROVIDERS),
            f"--via={via!r}",
            "name the provider that pushed the packet into the role's session",
        )
    _require_provider_allowed(registry, via, from_inst)

    packet_id = (args.packet or "").strip()
    inbox_dir, delivered_dir = _role_dirs(repo_root, role_id)
    found_pending = _find_packet(inbox_dir, packet_id)
    if found_pending is None:
        found_delivered = _find_packet(delivered_dir, packet_id)
        if found_delivered is not None:
            raise HandoffRelayRefusal(
                f"{HANDOFFS_REF}/{role_id}/delivered",
                f"packet '{packet_id}' is not pending (already delivered)",
                f"a pending packet '{packet_id}' in inbox/",
                "packet is already in delivered/",
                "no further delivery is needed",
            )
        raise HandoffRelayRefusal(
            f"{HANDOFFS_REF}/{role_id}/inbox",
            f"unknown packet '{packet_id}'",
            f"a pending packet '{packet_id}' in inbox/",
            "packet not found",
            "run 'list' to see pending packet ids",
        )
    src_path, packet = found_pending
    addressee = packet.get("to") if isinstance(packet.get("to"), dict) else {}
    sender = packet.get("from") if isinstance(packet.get("from"), dict) else {}
    if addressee.get("role") != role_id or sender.get("actor_id") != actor_id:
        raise HandoffRelayRefusal(
            f"{HANDOFFS_REF}/{role_id}",
            "only the sender can mark a packet delivered",
            f"a packet addressed to '{role_id}' and sent by '{actor_id}'",
            f"addressed to '{addressee.get('role')}', sent by "
            f"'{sender.get('actor_id')}'",
            "the receiver acks its own packets; relay the original packet "
            "unchanged or send a new one",
        )
    delivered_dir.mkdir(parents=True, exist_ok=True)
    dest_path = delivered_dir / src_path.name
    os.replace(src_path, dest_path)
    if args.json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "packet_id": packet_id,
                    "via": via,
                    "path": str(dest_path),
                },
                ensure_ascii=False,
            )
        )
    else:
        print(f"[OK] Packet {packet_id} delivered via {via}: {dest_path}")
    return 0


def _check_path_writable_readonly(target: Path) -> Tuple[bool, Path]:
    """Check whether `target` (or its nearest existing ancestor) is writable
    without creating any files or directories."""
    probe = target
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    return os.access(probe, os.W_OK), probe


def _recorded_chats_lines(repo_root: Path, installation_id: str) -> List[str]:
    """Wave S: the role chats manage launched on an installation — the
    ``launch.roles`` of its latest manage report. ``doctor`` only states them;
    an unreadable report is reported, never raised."""
    none = "Recorded chats: none"
    try:
        report_path, report = find_latest_report(repo_root, installation_id, "manage")
    except (ValueError, OSError):
        return [f"{none} (the manage report directory is unreadable)"]
    if report_path is None:
        return [f"{none} (no manage report for installation {installation_id})"]
    if report is None:
        return [f"{none} (the latest manage report is unreadable: {report_path})"]
    # find_latest_report returns validated reports only: a present launch
    # section has the closed shape of Wave S (dict roles, dict records).
    launch = report.get("launch")
    roles = launch.get("roles") if isinstance(launch, dict) else None
    if not isinstance(roles, dict) or not roles:
        return [f"{none} (the latest manage report records no launch)"]
    lines = [f"Recorded chats (latest manage report, installation {installation_id}):"]
    for role_id in sorted(roles, key=str):
        record = roles[role_id]
        session_id = record.get("session_id")
        if session_id:
            lines.append(f"  {role_id}  {session_id}  {record.get('activation')}")
        else:
            lines.append(f"  {role_id}  (no chat: {record.get('activation')})")
    return lines


def _launch_record_lines(
    repo_root: Path, installation_id: str, effective: Dict[str, str]
) -> List[str]:
    """Wave U: the interaction mode of the latest launch record next to the
    effective mode of the installation. Stated when it matters — under
    chain, or when the two differ. A difference is reported, never repaired:
    the registry and the launch record keep their values."""
    report_path, report, launch = _launch_record(repo_root, installation_id)
    if launch is not None:
        # A validated report names a mode or no key; absent means route.
        recorded = launch.get("interaction_mode", "route")
        head = (
            f"Launch record: {recorded} (run {report.get('run_id')}, "
            f"installation {installation_id})"
        )
        if recorded == effective["mode"]:
            return [f"{head} - matches the effective mode"]
        return [
            f"{head} - DIFFERS from the effective mode {effective['mode']}: the role "
            "chats were launched under another mode; relaunch the team "
            "(relaunch-team) or change the mode through manage-meta-project"
        ]
    if effective["mode"] != "chain":
        return []
    if report_path is None:
        why = f"no manage report for installation {installation_id}"
    elif report is None:
        why = f"the latest manage report is unreadable: {report_path}"
    else:
        why = "the latest manage report records no launch"
    return [f"Launch record: none ({why}) - chain needs role chats launched under chain"]


def _native_provider_lines(
    repo_root: Optional[Path],
    registry: Optional[Dict[str, Any]],
    located: Optional[Tuple[Dict[str, Any], str, str]],
) -> List[str]:
    """Wave S: what ``doctor`` states about native sessions — the dispatcher
    binding of the actor's installation, the provider it enables, and the
    chats manage launched on it. Wave U adds the effective interaction mode
    (resolved the way the inspector resolves it, never the raw registry key)
    and the mode of the latest launch record. Read-only in every state."""
    if located is None or registry is None:
        context = "actor unresolved" if registry is not None else "no registry"
        return [
            f"Dispatcher binding: unknown ({context})",
            f"Interaction mode: unknown ({context})",
            f"Native session provider: none ({context})",
            f"Recorded chats: none ({context})",
        ]
    _, _, inst_id = located
    binding, source = _declared_dispatcher_binding(registry, inst_id)
    if binding == "orchestrator-hosted":
        if _installation_harness(registry, inst_id) == "antigravity":
            provider = (
                "antigravity-agentapi (delivers into a role conversation via the "
                "app CLI; needs ANTIGRAVITY_LS_ADDRESS in the agent terminal)"
            )
        else:
            provider = "zcode-session (delivers into a launched role chat)"
    else:
        provider = "none (the dispatcher binding is not orchestrator-hosted)"
    mode = resolve_interaction_mode(registry, inst_id)
    mode_line = (
        f"Interaction mode: {mode['mode']} (installation {inst_id}, source: {mode['source']})"
    )
    if mode["note"]:
        mode_line += f" - {mode['note']}"
    lines = [
        f"Dispatcher binding: {binding} (installation {inst_id}, source: {source})",
        mode_line,
        f"Native session provider: {provider}",
    ]
    if repo_root is None:
        lines.append("Recorded chats: none (no repository)")
    else:
        lines.extend(_recorded_chats_lines(repo_root, inst_id))
        lines.extend(_launch_record_lines(repo_root, inst_id, mode))
    return lines


def _cmd_doctor(args: argparse.Namespace) -> int:
    repo_root = resolve_repo_root(args.repo_root)
    if repo_root is None:
        print("Repository root: not found (.agents/meta-project.json missing)")
        print("Relay policy: disabled (source: default)")
        for line in _native_provider_lines(None, None, None):
            print(line)
        return 0

    registry, load_error = load_registry(repo_root)
    if load_error or registry is None:
        print(f"Repository root: {repo_root}")
        print(f"Registry status: error ({load_error})")
        print("Relay policy: disabled (source: default)")
        for line in _native_provider_lines(repo_root, None, None):
            print(line)
        return 0

    policy_info = resolve_handoff_relay_policy(registry)
    inbox_root = repo_root / HANDOFFS_REL
    writable, checked_ancestor = _check_path_writable_readonly(inbox_root)

    actor_id = args.from_actor.strip()
    located = locate_binding(registry, actor_id)
    if located is not None:
        binding, role_id, inst_id = located
        denial = evaluate_actor_admission(registry, dict(binding, installation_id=inst_id))
        admission_status = "admitted" if denial is None else f"not admitted ({denial})"
        snippet_role = role_id
    else:
        role_id = "<unresolved>"
        admission_status = "unresolved"
        snippet_role = "<role_id>"

    # W13c: serve lives in the carrier adapter — the snippet names it BY
    # PATH (a string; the engine never imports the adapter layer). W15
    # P2-1: the carrier is the ROOT adapters/relay.py.
    script_abs = (
        Path(__file__).resolve().parent.parent / "adapters" / "relay.py"
    ).as_posix()
    mcp_snippet = {
        "command": "python",
        "args": [
            script_abs,
            "serve",
            "--role",
            snippet_role,
            "--from-actor",
            actor_id,
            "--repo-root",
            str(repo_root),
        ],
    }

    print(f"Relay policy: {policy_info['policy']} (source: {policy_info['source']})")
    print(
        f"Inbox root: {inbox_root} "
        f"(writable: {'yes' if writable else 'no'}, checked: {checked_ancestor})"
    )
    print(f"Actor: {actor_id} -> role: {role_id} ({admission_status})")
    for line in _native_provider_lines(repo_root, registry, located):
        print(line)
    print("Claude Code .mcp.json entry:")
    print(json.dumps(mcp_snippet, indent=2, ensure_ascii=False))
    print("Caveats:")
    print("  - Claude Code channels are a research preview; the protocol may change.")
    print(
        "  - Start the session with the channel named in --channels "
        "(custom servers: --dangerously-load-development-channels server:<name>)."
    )
    print("  - Interactive sessions only (not available in non-interactive/headless runs).")

    if policy_info["policy"] != "enabled":
        print(
            "[INFO] Handoff relay is disabled; no files were created and "
            "live relay commands will refuse until enabled."
        )
        return 0

    # W13c: the self-test moved with the carrier (it exercises
    # ChannelServer); the doctor delegates to it BY PATH — a subprocess
    # string, never an import (fail-closed: any failure is rc 1).
    relay_path = Path(__file__).resolve().parent.parent / "adapters" / "relay.py"
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", str(relay_path), "self-test"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        detail = (proc.stderr.strip() or proc.stdout.strip() or "no output")
        print(
            f"[ERROR] protocol self-test failed (rc={proc.returncode}): {detail}",
            file=sys.stderr,
        )
        return 1
    print("[OK] protocol self-test passed")
    return 0


# ---------------------------------------------------------------------------
# Argument parser and entrypoint
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Meta-project handoff relay engine — inbox, policy, gates, and "
            "doctor (the carrier surface lives in adapters/relay.py)."
        )
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_send = sub.add_parser("send", help="Queue a handoff packet for a target role")
    p_send.add_argument("--from-actor", required=True, help="Qualified sender actor_id")
    p_send.add_argument("--to-role", required=True, help="Target role id")
    p_send.add_argument(
        "--to-actor",
        default=None,
        help="Qualified recipient actor_id (W8.2): address the packet to ONE "
             "installation of the target role; the packet records the full "
             "recipient actor_id and installation",
    )
    p_send.add_argument("--skill", default=None, help="Optional skill directory name")
    p_send.add_argument("--subject", required=True, help="Single-line subject (1..200 chars)")
    p_send.add_argument("--body", default=None, help="Packet body text (1..16384 chars)")
    p_send.add_argument(
        "--body-file", default=None, help="UTF-8 file containing the packet body"
    )
    p_send.add_argument(
        "--facts-json",
        default=None,
        help="JSON object string or path to a JSON file of scalar facts",
    )
    p_send.add_argument("--plan-ref", default=None, help="Optional plan reference")
    # Wave U: the chain protocol (skills/relay-handoff/references/chain-protocol.md)
    p_send.add_argument(
        "--kind",
        default="handoff",
        choices=PACKET_KINDS,
        help="Packet kind: handoff (default), escalation or rework",
    )
    p_send.add_argument(
        "--roster",
        default=None,
        help=(
            "Launched role chats of the task: JSON array of {role, session_id} "
            "inline or as a path to a JSON file"
        ),
    )
    p_send.add_argument(
        "--attempt",
        default=None,
        help=f"Fix round of the packet, 1..{FIX_ROUNDS} (any round on an escalation)",
    )
    p_send.add_argument(
        "--mode",
        default=None,
        choices=VALID_INTERACTION_MODES,
        help=(
            "Interaction mode of the task; set by the recorded dispatcher on "
            "its first packet only"
        ),
    )
    p_send.add_argument("--repo-root", default=None, help="Repository root path")
    p_send.add_argument(
        "--dry-run", action="store_true", help="Print packet and target path without writing"
    )
    p_send.add_argument("--json", action="store_true", help="Emit JSON output")

    p_list = sub.add_parser("list", help="List handoff packets for a role")
    p_list.add_argument("--role", required=True, help="Role id")
    p_list.add_argument(
        "--include-delivered",
        action="store_true",
        help="Include delivered packets after pending ones",
    )
    p_list.add_argument("--repo-root", default=None, help="Repository root path")
    p_list.add_argument("--json", action="store_true", help="Emit JSON array")

    p_watch = sub.add_parser(
        "watch",
        help="Receiver-side: poll a role inbox and exit on the first new packet",
    )
    p_watch.add_argument("--role", required=True, help="Role id whose inbox is watched")
    p_watch.add_argument(
        "--actor",
        default=None,
        help="Your qualified actor_id (W8.2): the poll skips the packets "
             "addressed to another installation of the role, and the pending "
             "count becomes this watcher's own view",
    )
    p_watch.add_argument(
        "--known-ids",
        default=None,
        help="CSV of packet ids already read; they never trigger the exit "
             "(the ack-hygiene restart rule)",
    )
    p_watch.add_argument(
        "--expect",
        type=int,
        default=1,
        help="Exit once this many new packets have arrived (default 1)",
    )
    p_watch.add_argument(
        "--interval-seconds",
        type=float,
        default=20.0,
        help="Poll interval in seconds (default 20)",
    )
    p_watch.add_argument(
        "--timeout-minutes",
        type=float,
        default=None,
        help="Exit after this many minutes with a timed-out summary "
             "(default: none - exit on packet or kill)",
    )
    p_watch.add_argument("--repo-root", default=None, help="Repository root path")
    p_watch.add_argument("--json", action="store_true", help="Emit JSON output")
    p_watch.add_argument(
        "--summary-only",
        action="store_true",
        help="With --json: each new[] entry carries only the agreed metadata "
             "set (packet_id, kind, from.role, authority, subject, "
             "in_reply_to, created_at, body_chars, attempt when present) - "
             "never body/facts/roster",
    )

    p_read = sub.add_parser("read", help="Print the body of a handoff packet")
    p_read.add_argument("--role", required=True, help="Role id")
    p_read.add_argument("--packet", required=True, help="Packet id (h-...)")
    p_read.add_argument(
        "--actor",
        default=None,
        help="Your qualified actor_id (W8.2): enforce the packet's "
             "installation addressing — a packet addressed to another "
             "installation refuses",
    )
    p_read.add_argument("--repo-root", default=None, help="Repository root path")
    p_read.add_argument(
        "--json", action="store_true", help="Print the whole packet, not only its body"
    )
    p_read.add_argument(
        "--path-only",
        action="store_true",
        help="Print the resolved absolute packet file path for direct read_file",
    )
    p_read.add_argument(
        "--out",
        default=None,
        help="Write packet output atomically with LF line endings to <path>",
    )

    p_ack = sub.add_parser("ack", help="Move a pending packet from inbox/ to delivered/")
    p_ack.add_argument("--role", required=True, help="Role id")
    p_ack.add_argument("--packet", required=True, help="Packet id (h-...)")
    p_ack.add_argument(
        "--actor",
        default=None,
        help="Your qualified actor_id (W8.2): enforce the packet's "
             "installation addressing — a packet addressed to another "
             "installation refuses and stays pending",
    )
    p_ack.add_argument("--repo-root", default=None, help="Repository root path")

    p_delivered = sub.add_parser(
        "delivered",
        help="Sender-side: move a packet the sender delivered to delivered/",
    )
    p_delivered.add_argument("--from-actor", required=True, help="Qualified sender actor_id")
    p_delivered.add_argument("--role", required=True, help="Role id the packet is addressed to")
    p_delivered.add_argument("--packet", required=True, help="Packet id (h-...)")
    p_delivered.add_argument(
        "--via",
        required=True,
        help="Sender-side provider that pushed the packet (zcode-session or antigravity-agentapi)",
    )
    p_delivered.add_argument("--repo-root", default=None, help="Repository root path")
    p_delivered.add_argument("--json", action="store_true", help="Emit JSON output")

    p_doctor = sub.add_parser(
        "doctor", help="Inspect relay state, print registration snippet, and self-test"
    )
    p_doctor.add_argument("--from-actor", required=True, help="Qualified actor_id")
    p_doctor.add_argument("--repo-root", default=None, help="Repository root path")

    return parser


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
        "send": _cmd_send,
        "list": _cmd_list,
        "watch": _cmd_watch,
        "read": _cmd_read,
        "ack": _cmd_ack,
        "delivered": _cmd_delivered,
        "doctor": _cmd_doctor,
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
        print(f"[ERROR] Unexpected handoff_channel failure: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
