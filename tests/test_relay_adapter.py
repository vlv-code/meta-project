#!/usr/bin/env python3
"""Carrier-adapter tests for scripts/_adapters/relay.py — the W13c CLI-surface
split of the relay (adjudication h-5e3b45304b2d, option (a), owner word
2026-12-22).

The carrier subcommands (push, conv-create-idle, conv-status, conv-update,
conv-list, serve — plus the doctor-delegated protocol self-test) live in the
adapter layer here; the engine (scripts/handoff_channel.py, runtime/Handoff)
keeps send/list/watch/read/ack/delivered/doctor. The carrier imports the
engine (adapter ➔ runtime legal); the engine never imports the carrier.

RED-first: the contract class below failed while the split had not landed
(captured 2026-12-22); the split lands with it GREEN. The carrier suite
below the contracts moved here verbatim at W13c.

Zero-dependency: Python 3.10+ stdlib only.
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestW13cSplitContracts(unittest.TestCase):
    """The split contracts — every carrier name in the engine reddens until
    the cut lands, and the engine's carrier names redden until it leaves."""

    CARRIER_NAMES = (
        "_cmd_push", "_cmd_conv_create_idle", "_cmd_conv_status",
        "_cmd_conv_update", "_cmd_conv_list", "_cmd_serve",
        "_run_protocol_self_test", "ChannelServer", "_QueueStream",
        "_ag_message_text", "_ag_message_refusal", "_ag_char_name", "_ag_cap",
        "_ag_conv_rpc", "_ag_require_answered", "_ag_require_same_conversation",
        "_ag_annotations_cover", "_ag_parse_loopback_address", "_scrub_secret",
        "_NoRedirectHandler", "_require_ag_dispatcher",
        "_require_push_conversation_allowed", "_validate_ag_cli_flag",
        "_truncate_channel_content", "_build_channel_meta",
        "AG_CLI_NAME", "AG_CARRIER_REF", "AG_MAX_MESSAGE_LEN",
        "MAX_CHANNEL_CONTENT_LEN", "TRUNCATION_MARKER", "HANDOFF_REPLY_TOOL",
        "INSTRUCTIONS", "SERVER_INFO", "DEFAULT_PROTOCOL_VERSION",
    )
    ENGINE_SUBCOMMANDS = ("send", "list", "watch", "read", "ack", "delivered", "doctor")
    CARRIER_SUBCOMMANDS = (
        "push", "conv-create-idle", "conv-status", "conv-update", "conv-list",
        "serve", "self-test",
    )

    @staticmethod
    def _choices(parser):
        action = next(
            a for a in parser._actions
            if isinstance(a, argparse._SubParsersAction)
        )
        return set(action.choices)

    def test_the_relay_module_exists_and_owns_the_carrier_surface(self):
        from scripts._adapters import relay

        for name in self.CARRIER_NAMES:
            self.assertTrue(
                hasattr(relay, name), f"relay.py must own {name}"
            )
        self.assertTrue(callable(getattr(relay, "build_parser", None)))
        self.assertTrue(callable(getattr(relay, "main", None)))

    def test_the_engine_no_longer_carries_the_names(self):
        from scripts import handoff_channel

        for name in self.CARRIER_NAMES:
            self.assertFalse(
                hasattr(handoff_channel, name),
                f"the engine must not carry {name} — it moved to the carrier",
            )

    def test_the_engine_cli_choices_are_exactly_the_seven(self):
        from scripts import handoff_channel

        self.assertEqual(
            self._choices(handoff_channel.build_parser()),
            set(self.ENGINE_SUBCOMMANDS),
        )

    def test_the_relay_cli_choices_are_exactly_the_carrier_seven(self):
        from scripts._adapters import relay

        self.assertEqual(
            self._choices(relay.build_parser()),
            set(self.CARRIER_SUBCOMMANDS),
        )

    def test_the_shared_provider_vocabulary_stays_engine_side(self):
        """The adjudicated refinement: SENDER_DELIVERY_PROVIDERS /
        PROVIDER_PRECONDITIONS are engine-consumed (send --via, delivered
        --via, _require_provider_allowed) — they stay; the AG_ carrier
        constants move."""
        from scripts import handoff_channel

        self.assertTrue(hasattr(handoff_channel, "SENDER_DELIVERY_PROVIDERS"))
        self.assertTrue(hasattr(handoff_channel, "PROVIDER_PRECONDITIONS"))
        self.assertTrue(hasattr(handoff_channel, "_require_provider_allowed"))

    def test_the_dispatch_engine_attributes_survive(self):
        """hooks/dispatch.py's three loader sites getattr these two names
        off the ENGINE module — the split must not move them."""
        from scripts import handoff_channel

        for name in ("_launch_record", "_recorded_dispatcher_actor"):
            self.assertTrue(
                callable(getattr(handoff_channel, name, None)),
                f"{name} must survive engine-side (dispatch reads it)",
            )

    def test_the_engine_source_states_no_adapter_import(self):
        """Source-level direction guard: the engine never imports the
        adapter layer (the graph-level lock is test_layer_boundaries)."""
        source = (REPO_ROOT / "scripts" / "handoff_channel.py").read_text(
            encoding="utf-8"
        )
        for node in ast.walk(ast.parse(source)):
            modules = []
            if isinstance(node, ast.ImportFrom) and node.module:
                modules = [node.module]
            elif isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            for module in modules:
                self.assertNotIn(
                    "_adapters", module,
                    "the engine must not import the adapter layer",
                )
                self.assertNotIn(
                    "relay", module,
                    "the engine must not import the carrier module",
                )


# ---------------------------------------------------------------------------
# W13c carrier suite — the test bodies below moved verbatim from
# tests/test_handoff_channel.py (the former mixed module). Shared fixtures:
# tests/_relay_fixtures.py. The engine-command sites (send / read /
# delivered / doctor) run through _run_engine_cli; everything else defaults
# to relay.py.
# ---------------------------------------------------------------------------

from tests._relay_fixtures import (  # noqa: E402  (W13c shared fixtures)
    _ABSENT,
    _ag_actor,
    _build_ag_repo,
    _build_repo,
    _write_text,
    ACTOR_ALPHA,
    ACTOR_BETA,
    AG_ACTOR_ALPHA,
    AG_ACTOR_DISPATCHER,
    AG_INSTALL,
    AG_PROJECT,
    AntigravityFixture,
    HandoffFixtureTest,
    REGISTRY_REL,
    RELAY_SCRIPT_PATH,
)
from tests._relay_fixtures import _run_cli as _run_engine_cli  # noqa: E402


def _run_cli(args, **kwargs):
    """The carrier default: the relay.py CLI (W13c). The engine commands
    (send / read / delivered / doctor ...) run through _run_engine_cli."""
    kwargs.setdefault("script", RELAY_SCRIPT_PATH)
    return _run_engine_cli(args, **kwargs)


class _ServeClient:
    """Line-oriented JSON-RPC client driving `relay.py serve` over pipes."""

    def __init__(
        self,
        cwd: Path,
        role: str,
        actor: str,
        *,
        poll_ms: int = 50,
        repo_root: Optional[Path] = None,
    ) -> None:
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            str(RELAY_SCRIPT_PATH),
            "serve",
            "--role",
            role,
            "--from-actor",
            actor,
            "--poll-ms",
            str(poll_ms),
        ]
        if repo_root is not None:
            cmd += ["--repo-root", str(repo_root)]
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self._out_q: queue.Queue[Optional[str]] = queue.Queue()
        self._err_lines: List[str] = []
        self.raw_stdout_lines: List[str] = []
        self._out_thread = threading.Thread(target=self._pump_stdout, daemon=True)
        self._err_thread = threading.Thread(target=self._pump_stderr, daemon=True)
        self._out_thread.start()
        self._err_thread.start()

    def _pump_stdout(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self.raw_stdout_lines.append(line)
            self._out_q.put(line)
        self._out_q.put(None)

    def _pump_stderr(self) -> None:
        assert self.proc.stderr is not None
        for line in self.proc.stderr:
            self._err_lines.append(line)

    @property
    def stderr_text(self) -> str:
        return "".join(self._err_lines)

    def send_raw(self, raw_line: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(raw_line)
        if not raw_line.endswith("\n"):
            self.proc.stdin.write("\n")
        self.proc.stdin.flush()

    def send_json(self, payload: Dict[str, Any]) -> None:
        self.send_raw(json.dumps(payload, ensure_ascii=False))

    def recv_json(self, timeout: float = 5.0) -> Dict[str, Any]:
        try:
            line = self._out_q.get(timeout=timeout)
        except queue.Empty as exc:
            raise AssertionError(
                f"Timed out waiting for JSON-RPC line; stderr={self.stderr_text!r}"
            ) from exc
        if line is None:
            raise AssertionError(
                f"Unexpected EOF on server stdout; rc={self.proc.poll()}, "
                f"stderr={self.stderr_text!r}"
            )
        return json.loads(line)

    def expect_quiet(self, duration: float = 0.25) -> None:
        try:
            line = self._out_q.get(timeout=duration)
        except queue.Empty:
            return
        raise AssertionError(f"Expected no stdout message, got: {line!r}")

    def close(self, timeout: float = 5.0) -> int:
        if self.proc.stdin and not self.proc.stdin.closed:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        try:
            rc = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            rc = self.proc.wait(timeout=timeout)
        self._out_thread.join(timeout=2.0)
        self._err_thread.join(timeout=2.0)
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream and not stream.closed:
                try:
                    stream.close()
                except OSError:
                    pass
        return rc


# ---------------------------------------------------------------------------
# 6, 7, 8. serve MCP channel provider through real pipes
# ---------------------------------------------------------------------------
class TestServeChannelProvider(HandoffFixtureTest):
    def _send_packet(
        self,
        subject: str,
        body: str,
        *,
        skill: Optional[str] = None,
        plan_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
        cmd = [
            "send",
            "--from-actor", ACTOR_ALPHA,
            "--to-role", "agent-beta",
            "--subject", subject,
            "--body", body,
            "--json",
        ]
        if skill is not None:
            cmd += ["--skill", skill]
        if plan_ref is not None:
            cmd += ["--plan-ref", plan_ref]
        res = _run_engine_cli(cmd, cwd=self.root)
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)

    def test_6_serve_initialize_polling_order_and_truncation(self) -> None:
        _build_repo(self.root, delegation_level="controlled", skills=["relay-handoff"])
        # Write a packet BEFORE serve starts -> must NOT be pushed before initialized
        p1 = self._send_packet(
            "Pre-existing handoff",
            "Body one",
            skill="relay-handoff",
            plan_ref="plan.md#1",
        )

        client = _ServeClient(self.root, "agent-beta", ACTOR_BETA, poll_ms=40)
        try:
            # 1. initialize
            client.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25"},
                }
            )
            init_resp = client.recv_json()
            self.assertEqual(init_resp["jsonrpc"], "2.0")
            self.assertEqual(init_resp["id"], 1)
            result = init_resp["result"]
            self.assertEqual(result["protocolVersion"], "2025-11-25")
            self.assertEqual(result["capabilities"]["experimental"]["claude/channel"], {})
            self.assertNotIn(
                "claude/channel/permission",
                result["capabilities"]["experimental"],
            )
            self.assertIn("tools", result["capabilities"])
            self.assertEqual(
                result["serverInfo"],
                {"name": "meta-project-handoff", "version": "1.0.0"},
            )
            instructions = result["instructions"]
            self.assertIsInstance(instructions, str)
            self.assertLessEqual(len(instructions), 800)
            for token in (
                "notifications/claude/channel",
                "notify_only",
                "approved_plan",
                "autonomous",
                "handoff_reply",
            ):
                self.assertIn(token, instructions)

            # Packet present before notifications/initialized MUST NOT be pushed early
            client.expect_quiet(duration=0.25)
            self.assertTrue(Path(p1["path"]).is_file(), "packet must remain in inbox before initialized")

            # 2. notifications/initialized -> triggers polling and delivers p1
            client.send_json({"jsonrpc": "2.0", "method": "notifications/initialized"})
            notif1 = client.recv_json(timeout=3.0)
            self.assertEqual(notif1["jsonrpc"], "2.0")
            self.assertEqual(notif1["method"], "notifications/claude/channel")
            params1 = notif1["params"]
            self.assertTrue(params1["content"].startswith("Pre-existing handoff\n\nBody one"))
            meta1 = params1["meta"]
            self.assertEqual(meta1["packet_id"], p1["packet_id"])
            self.assertEqual(meta1["kind"], "handoff")
            self.assertEqual(meta1["from_role"], "agent-alpha")
            self.assertEqual(meta1["from_actor"], ACTOR_ALPHA)
            self.assertEqual(meta1["skill"], "relay-handoff")
            self.assertEqual(meta1["authority"], "approved_plan")
            self.assertEqual(meta1["to_role"], "agent-beta")
            self.assertEqual(meta1["plan_ref"], "plan.md#1")
            for k, v in meta1.items():
                self.assertIsInstance(v, str, f"meta[{k}] must be a string")

            self._assert_delivered_soon(p1["path"])

            # 3. Second packet written later (no skill, long body > 12000 chars -> truncated)
            time.sleep(0.05)
            p2 = self._send_packet("Second handoff", "Z" * 13000)
            notif2 = client.recv_json(timeout=3.0)
            self.assertEqual(notif2["method"], "notifications/claude/channel")
            self.assertEqual(notif2["params"]["meta"]["packet_id"], p2["packet_id"])
            self.assertNotIn("skill", notif2["params"]["meta"])
            self.assertNotIn("plan_ref", notif2["params"]["meta"])
            content2 = notif2["params"]["content"]
            self.assertTrue(content2.startswith("Second handoff\n\n"))
            self.assertLessEqual(len(content2), 12000)
            self.assertTrue(content2.endswith("... [truncated]"))
            self._assert_delivered_soon(p2["path"])

            rc = client.close()
            self.assertEqual(rc, 0, f"stderr={client.stderr_text}")
            for raw in client.raw_stdout_lines:
                json.loads(raw)
        finally:
            if client.proc.poll() is None:
                client.close()

    def test_7_tools_list_and_tools_call_reply_and_errors(self) -> None:
        _build_repo(self.root)
        p1 = self._send_packet("Audit changes", "Check module X.")

        client = _ServeClient(self.root, "agent-beta", ACTOR_BETA, poll_ms=40)
        try:
            client.send_json({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            init_resp = client.recv_json()
            self.assertEqual(init_resp["result"]["protocolVersion"], "2025-06-18")

            client.send_json({"jsonrpc": "2.0", "method": "notifications/initialized"})
            notif = client.recv_json(timeout=3.0)
            self.assertEqual(notif["params"]["meta"]["packet_id"], p1["packet_id"])

            # tools/list
            client.send_json({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            tools_resp = client.recv_json()
            tools = tools_resp["result"]["tools"]
            self.assertEqual(len(tools), 1)
            tool = tools[0]
            self.assertEqual(tool["name"], "handoff_reply")
            self.assertLessEqual(len(tool["description"]), 200)
            schema = tool["inputSchema"]
            self.assertEqual(schema["type"], "object")
            self.assertEqual(schema["required"], ["packet_id", "text"])
            self.assertIs(schema["additionalProperties"], False)
            self.assertEqual(
                set(schema["properties"].keys()),
                {"packet_id", "text", "verdict"},
            )
            self.assertEqual(
                schema["properties"]["verdict"]["enum"],
                ["pass", "fail", "info"],
            )

            # tools/call: valid reply
            client.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "handoff_reply",
                        "arguments": {
                            "packet_id": p1["packet_id"],
                            "text": "All tests green.",
                            "verdict": "pass",
                        },
                    },
                }
            )
            call_resp = client.recv_json()
            call_res = call_resp["result"]
            self.assertIs(call_res["isError"], False)
            self.assertIn("queued for agent-alpha:", call_res["content"][0]["text"])

            alpha_inbox = self.root / ".agents" / "handoffs" / "agent-alpha" / "inbox"
            reply_files = list(alpha_inbox.glob("*.json"))
            self.assertEqual(len(reply_files), 1)
            reply_raw = reply_files[0].read_bytes()
            self.assertNotIn(b"\r", reply_raw)
            reply = json.loads(reply_raw.decode("utf-8"))
            self.assertEqual(reply["kind"], "reply")
            self.assertEqual(reply["in_reply_to"], p1["packet_id"])
            self.assertEqual(
                reply["from"],
                {
                    "role": "agent-beta",
                    "actor_id": ACTOR_BETA,
                    "installation": "cc-main",
                },
            )
            self.assertEqual(reply["to"], {"role": "agent-alpha"})
            self.assertIsNone(reply["skill"])
            self.assertEqual(reply["authority"], "notify_only")
            self.assertEqual(reply["subject"], "Re: Audit changes")
            self.assertEqual(reply["body"], "All tests green.")
            self.assertEqual(reply["facts"], {"verdict": "pass"})

            # tools/call: unknown packet_id -> isError: true
            client.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "handoff_reply",
                        "arguments": {
                            "packet_id": "h-000000000000",
                            "text": "No such packet",
                        },
                    },
                }
            )
            err_call = client.recv_json()
            self.assertIs(err_call["result"]["isError"], True)
            self.assertIn("h-000000000000", err_call["result"]["content"][0]["text"])

            # tools/call: unknown tool name -> JSON-RPC error -32602
            client.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": "other_tool", "arguments": {}},
                }
            )
            bad_tool = client.recv_json()
            self.assertEqual(bad_tool["error"]["code"], -32602)

            rc = client.close()
            self.assertEqual(rc, 0)
            for raw in client.raw_stdout_lines:
                json.loads(raw)
        finally:
            if client.proc.poll() is None:
                client.close()

    def test_8_unknown_method_malformed_line_ping_and_valid_json_stdout(self) -> None:
        _build_repo(self.root)
        client = _ServeClient(self.root, "agent-beta", ACTOR_BETA, poll_ms=50)
        try:
            # Unknown method with id -> -32601
            client.send_json({"jsonrpc": "2.0", "id": 10, "method": "no/such/method"})
            resp_unknown = client.recv_json()
            self.assertEqual(resp_unknown["id"], 10)
            self.assertEqual(resp_unknown["error"]["code"], -32601)

            # Other notification -> ignored
            client.send_json({"jsonrpc": "2.0", "method": "notifications/cancelled"})

            # Malformed line -> logged to stderr, server continues
            client.send_raw("{this is not valid json")

            # Ping after malformed line -> {}
            client.send_json({"jsonrpc": "2.0", "id": 11, "method": "ping"})
            resp_ping = client.recv_json()
            self.assertEqual(resp_ping, {"jsonrpc": "2.0", "id": 11, "result": {}})

            rc = client.close()
            self.assertEqual(rc, 0)
            self.assertTrue(len(client.raw_stdout_lines) >= 2)
            for raw in client.raw_stdout_lines:
                parsed = json.loads(raw)
                self.assertEqual(parsed.get("jsonrpc"), "2.0")
            self.assertTrue(
                len(client.stderr_text.strip()) > 0,
                "malformed line should be logged to stderr",
            )
        finally:
            if client.proc.poll() is None:
                client.close()


# ---------------------------------------------------------------------------
# 10. Delivery order (dispatcher hardening, 2026-12-01): at-least-once
# ---------------------------------------------------------------------------
class TestDeliveryOrderHardening(HandoffFixtureTest):
    """A packet is sent before it is marked delivered. A crash in between
    re-sends it on the next start (the receiver de-duplicates by packet_id);
    the reverse order could lose a packet silently."""

    def _pending_packet_for_beta(self) -> Path:
        _build_repo(self.root, handoff_relay="enabled")
        res = _run_engine_cli(
            [
                "send", "--from-actor", ACTOR_ALPHA, "--to-role", "agent-beta",
                "--subject", "Review step 7", "--body", "Facts attached.",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
        files = sorted(inbox.glob("*.json"))
        self.assertEqual(len(files), 1)
        return files[0]

    def _server(self, out_stream: Any) -> Any:
        from scripts._adapters import relay

        registry = json.loads((self.root / REGISTRY_REL).read_text(encoding="utf-8"))
        return relay.ChannelServer(
            self.root, "agent-beta", ACTOR_BETA, "cc-main", registry,
            io.StringIO(), out_stream, io.StringIO(), poll_ms=50,
        )

    def test_packet_is_still_pending_at_the_moment_it_is_sent(self) -> None:
        packet_path = self._pending_packet_for_beta()
        seen: List[bool] = []

        class RecordingOut:
            def write(self, data: str) -> int:
                seen.append(packet_path.exists())
                return len(data)

            def flush(self) -> None:
                pass

        self._server(RecordingOut())._deliver_pending()
        self.assertEqual(seen, [True], "the notification must be written while the packet is still pending")
        self.assertFalse(packet_path.exists())
        self.assertEqual(len(list((packet_path.parent.parent / "delivered").glob("*.json"))), 1)

    def test_send_failure_leaves_the_packet_pending(self) -> None:
        packet_path = self._pending_packet_for_beta()

        class BrokenOut:
            def write(self, data: str) -> int:
                raise OSError("broken pipe")

            def flush(self) -> None:
                pass

        server = self._server(BrokenOut())
        server._deliver_pending()
        self.assertTrue(packet_path.exists(), "a packet that was never sent must stay pending")
        self.assertEqual(
            list((packet_path.parent.parent / "delivered").glob("*.json")),
            [],
            "nothing may be marked delivered when the send failed",
        )
        self.assertTrue(server._stop_event.is_set(), "the poller must stop instead of spinning")


# ---------------------------------------------------------------------------
# 11. Antigravity native carrier (lane N1, Assignment 8): the antigravity-agentapi
#     sender provider and the push helper. No live Antigravity call, no network:
#     the carrier is a fake agentapi the test writes onto PATH — agentapi.bat
#     (CRLF batch) on Windows, a file named exactly agentapi (LF only,
#     #!/bin/sh first line, mode 0755) on POSIX, one neutral spec behind both.
#     The CSRF token is a sentinel the helper must never read, print or log.
# ---------------------------------------------------------------------------


AG_TOKEN_SENTINEL = "SENTINEL-CSRF-DO-NOT-LEAK-9f3a"
AG_CONV_NEW = "conv-new-42"
AG_CONV_EXISTING = "conv-existing-7"
AG_LS_ADDRESS = "127.0.0.1:9"

AG_NEW_ANSWER = json.dumps(
    {"response": {"newConversation": {"prompt": "x", "conversationId": AG_CONV_NEW}}}
)
AG_SEND_ANSWER = json.dumps(
    {"response": {"sendMessage": {"recipientId": AG_CONV_EXISTING, "content": "x"}}}
)
# The characters cmd.exe interprets through the batch wrapper (design 10.3).
AG_REFUSED_CHARS = ["&", "|", "<", ">", "^", "%", "!", '"', "(", ")"]


def _ag_spec(
    stdout: Optional[List[str]] = None,
    stderr: Optional[List[str]] = None,
    exit_code: int = 0,
    sleep: int = 0,
    args_log: Optional[Path] = None,
) -> Dict[str, Any]:
    """The platform-neutral description of the fake agentapi: what to print
    on stdout, what on stderr, the exit code, a sleep. The two translators
    below render it in each script language; no test passes script syntax of
    its own to the fixture."""
    return {
        "stdout": list(stdout or ()),
        "stderr": list(stderr or ()),
        "exit_code": exit_code,
        "sleep": sleep,
        "args_log": str(args_log) if args_log is not None else None,
    }


def _ag_batch_body(spec: Dict[str, Any]) -> str:
    """The cmd.exe batch body (Windows) of one spec: CRLF, @echo off first,
    the sleep as a ping, the stdout lines as echo, the stderr lines through
    1>&2, the exit code through exit /b — the bytes the fixture wrote before
    the N1 follow-up lane, shape for shape."""
    lines = ["@echo off"]
    if spec.get("args_log"):
        lines.append(f'echo %*>>"{spec["args_log"]}"')
    if spec.get("sleep"):
        lines.append(f"ping -n {int(spec['sleep'])} 127.0.0.1 > nul")
    for line in spec.get("stdout", ()):
        lines.append("echo " + line)
    for line in spec.get("stderr", ()):
        lines.append("echo " + line + " 1>&2")
    if spec.get("exit_code"):
        lines.append(f"exit /b {int(spec['exit_code'])}")
    return "".join(line + "\r\n" for line in lines)


def _ag_sh_body(spec: Dict[str, Any]) -> str:
    """The /bin/sh body (POSIX) of one spec: LF only, the shebang first,
    printf '%s\\n' as the printer (the /bin/sh may interpret echo escapes),
    single quotes escaped, no cmd syntax anywhere. The sleep is terminal:
    `exec sleep` replaces the script process, so the carrier's timeout kill
    reaches the sleeper itself and no orphan child is left behind (the
    design note of the packet) — the lines after it are unreachable by
    design: the only sleeping spec is the hanging CLI, whose answer must
    never arrive."""
    lines = ["#!/bin/sh"]
    if spec.get("args_log"):
        quoted_log = str(spec["args_log"]).replace("'", "'\\''")
        lines.append(f"printf '%s ' \"$@\" >> '{quoted_log}'; printf '\\n' >> '{quoted_log}'")
    if spec.get("sleep"):
        lines.append(f"exec sleep {int(spec['sleep'])}")
        return "\n".join(lines) + "\n"
    for line in spec.get("stdout", ()):
        lines.append("printf '%s\\n' '" + line.replace("'", "'\\''") + "'")
    for line in spec.get("stderr", ()):
        lines.append("printf '%s\\n' '" + line.replace("'", "'\\''") + "' >&2")
    if spec.get("exit_code"):
        lines.append(f"exit {int(spec['exit_code'])}")
    return "\n".join(lines) + "\n"


def _fake_ag_dir(base: Path, spec: Dict[str, Any], *, platform_name: Optional[str] = None) -> Path:
    """Write the purpose-built fake agentapi for one neutral spec under
    base/fakebin and return that directory; the carrier resolves it through
    shutil.which("agentapi"). The target platform is an explicit argument
    (the default the real one): Windows gets agentapi.bat (CRLF batch, as
    before); POSIX gets a file named exactly agentapi — LF only, #!/bin/sh
    first line, mode 0o755 — because which() on POSIX needs an executable
    of exactly that name; PATHEXT is a Windows habit."""
    d = base / "fakebin"
    d.mkdir(parents=True, exist_ok=True)
    if platform_name is None:
        platform_name = "windows" if sys.platform == "win32" else "posix"
    if platform_name == "windows":
        (d / "agentapi.bat").write_bytes(_ag_batch_body(spec).encode("utf-8"))
    elif platform_name == "posix":
        script = d / "agentapi"
        script.write_bytes(_ag_sh_body(spec).encode("utf-8"))
        os.chmod(script, 0o755)
    else:
        raise ValueError(f"unknown fake-agentapi platform: {platform_name}")
    return d


def _ag_env(
    fake_dir: Optional[Path] = None,
    *,
    ls: bool = True,
    ls_address: Optional[str] = None,
    token: Optional[str] = AG_TOKEN_SENTINEL,
    path_override: Optional[str] = None,
    conversation_id: Optional[str] = None,
    project_id: Optional[str] = None,
) -> Dict[str, str]:
    env: Dict[str, str] = {}
    if ls_address is not None:
        env["ANTIGRAVITY_LS_ADDRESS"] = ls_address
    elif ls:
        env["ANTIGRAVITY_LS_ADDRESS"] = AG_LS_ADDRESS
    if token is not None:
        env["ANTIGRAVITY_CSRF_TOKEN"] = token
    if conversation_id is not None:
        env["ANTIGRAVITY_CONVERSATION_ID"] = conversation_id
    if project_id is not None:
        env["ANTIGRAVITY_PROJECT_ID"] = project_id
    if path_override is not None:
        env["PATH"] = path_override
    elif fake_dir is not None:
        env["PATH"] = str(fake_dir) + os.pathsep + os.environ["PATH"]
    return env


class TestAntigravityFakeFixture(unittest.TestCase):
    """The fixture contract (lane N1 follow-up, packet h-a1b885709fdb): the
    fake agentapi is platform-aware from one neutral spec. The POSIX artifact
    can be requested and asserted on any host — the name, the shebang, the
    LF-only bytes and the exec-bit call — and the two translators are pure
    functions of the spec with their own tests. These run on Windows too:
    the artifact is asked for explicitly, never assumed from the host."""

    def test_the_posix_artifact_is_named_agentapi_with_a_shebang_and_lf_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _fake_ag_dir(Path(tmp), _ag_spec(stdout=["x"]), platform_name="posix")
            script = d / "agentapi"
            self.assertTrue(script.exists(), "POSIX: a file named exactly agentapi")
            self.assertFalse((d / "agentapi.bat").exists(), "POSIX: no batch file beside it")
            raw = script.read_bytes()
            self.assertNotIn(b"\r", raw, "POSIX: LF-only bytes, no carriage return anywhere")
            self.assertTrue(raw.startswith(b"#!/bin/sh\n"), "POSIX: the shebang is the first line")

    def test_the_posix_artifact_carries_the_exec_bit_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            from unittest import mock

            with mock.patch("os.chmod") as chmod:
                _fake_ag_dir(Path(tmp), _ag_spec(stdout=["x"]), platform_name="posix")
            calls = [c for c in chmod.call_args_list if c.args]
            self.assertTrue(calls, "the exec bit is set through an os.chmod call")
            self.assertIn(0o755, [c.args[1] for c in calls], "the mode is 0o755")
            self.assertTrue(
                all(str(c.args[0]).replace("\\", "/").endswith("/agentapi") for c in calls),
                "the chmod targets the agentapi file, not a batch",
            )

    def test_the_translators_render_one_plain_spec_in_both_script_languages(self):
        spec = _ag_spec(stdout=['say "hi"'], stderr=["warn"], exit_code=1)
        batch = _ag_batch_body(spec)
        sh = _ag_sh_body(spec)
        # Windows: the CRLF batch as today — @echo off first, the lines in
        # order, the stderr through 1>&2, the exit through exit /b.
        self.assertTrue(batch.startswith("@echo off\r\n"))
        self.assertNotIn("\n", batch.replace("\r\n", ""), "every LF belongs to a CRLF")
        self.assertIn('echo say "hi"\r\n', batch)
        self.assertIn("echo warn 1>&2\r\n", batch)
        self.assertIn("exit /b 1\r\n", batch)
        self.assertNotIn("ping -n", batch, "no sleep in the spec, no ping")
        # POSIX: the shebang, LF only, printf as the printer, no cmd syntax.
        self.assertTrue(sh.startswith("#!/bin/sh\n"))
        self.assertNotIn("\r", sh, "the POSIX body is LF-only")
        for cmd_syntax in ("@echo off", "exit /b", "ping -n", "> nul", "1>&2"):
            self.assertNotIn(cmd_syntax, sh, f"the POSIX branch carries no {cmd_syntax}")
        self.assertIn("printf '%s\\n' 'say \"hi\"'\n", sh)
        self.assertIn("printf '%s\\n' 'warn' >&2\n", sh)
        self.assertIn("exit 1\n", sh)

    def test_the_sleep_spec_shapes_the_posix_kill_to_reach_the_sleeper(self):
        spec = _ag_spec(stdout=[AG_NEW_ANSWER], sleep=6)
        batch = _ag_batch_body(spec)
        sh = _ag_sh_body(spec)
        # Windows: the ping first, the answer after — as today.
        body_lines = batch.split("\r\n")
        self.assertEqual(body_lines[0], "@echo off")
        self.assertEqual(body_lines[1], "ping -n 6 127.0.0.1 > nul")
        self.assertTrue(body_lines[2].startswith("echo "), "the answer follows the sleep")
        # POSIX: exec sleep is terminal — the script process IS the sleeper,
        # so the carrier's timeout kill reaches it and no orphan child is
        # left behind (the design note of the packet). The answer lines are
        # unreachable by design: the only sleeping spec is the hanging CLI,
        # whose answer must never arrive.
        self.assertEqual(sh, "#!/bin/sh\nexec sleep 6\n")

    def test_the_default_platform_is_the_real_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _fake_ag_dir(Path(tmp), _ag_spec(stdout=["x"]))
            expected = "agentapi.bat" if sys.platform == "win32" else "agentapi"
            self.assertTrue((d / expected).exists(), f"the default writes {expected} on this host")
            self.assertFalse((d / ("agentapi" if expected == "agentapi.bat" else "agentapi.bat")).exists())


class TestAntigravityProviderPrecondition(AntigravityFixture):
    def test_delivered_via_antigravity_agentapi_accepted_on_a_hosted_ag_installation(self) -> None:
        packet_id = self.send_packet()
        res = _run_engine_cli(
            [
                "delivered", "--from-actor", AG_ACTOR_ALPHA, "--role", "agent-beta",
                "--packet", packet_id, "--via", "antigravity-agentapi",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("antigravity-agentapi", res.stdout)
        delivered = self.root / ".agents" / "handoffs" / "agent-beta" / "delivered"
        self.assertEqual(len(list(delivered.glob("*.json"))), 1)
        self.assertEqual(self.inbox_count(), 0)

    def test_delivered_via_antigravity_agentapi_refused_on_a_standalone_binding(self) -> None:
        _build_ag_repo(self.root, binding="standalone")
        packet_id = self.send_packet()
        res = _run_engine_cli(
            [
                "delivered", "--from-actor", AG_ACTOR_ALPHA, "--role", "agent-beta",
                "--packet", packet_id, "--via", "antigravity-agentapi",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("orchestrator-hosted", res.stderr)
        self.assertEqual(self.inbox_count(), 1, "a refused delivery moves nothing")

    def test_delivered_via_antigravity_agentapi_refused_off_the_antigravity_harness(self) -> None:
        _build_ag_repo(self.root, harness="zcode")
        zcode_alpha = _ag_actor("agent-alpha", "zcode")
        packet_id = self.send_packet(actor=zcode_alpha)
        res = _run_engine_cli(
            [
                "delivered", "--from-actor", zcode_alpha, "--role", "agent-beta",
                "--packet", packet_id, "--via", "antigravity-agentapi",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("harness", res.stderr, "the refusal names the harness precondition")
        self.assertIn("antigravity", res.stderr)
        self.assertEqual(self.inbox_count(), 1, "a refused delivery moves nothing")

    def test_delivered_via_an_unknown_provider_is_still_refused(self) -> None:
        packet_id = self.send_packet()
        res = _run_engine_cli(
            [
                "delivered", "--from-actor", AG_ACTOR_ALPHA, "--role", "agent-beta",
                "--packet", packet_id, "--via", "not-a-provider",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("unsupported delivery provider", res.stderr)


class TestAntigravityPushContract(AntigravityFixture):
    def test_new_conversation_path_prints_the_id_and_leaves_the_packet_pending(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn(AG_CONV_NEW, res.stdout)
        self.assertEqual(self.inbox_count(), 1, "push does not move the packet")

    def test_send_message_path_prints_the_target_id(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_SEND_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--conversation", AG_CONV_EXISTING,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn(AG_CONV_EXISTING, res.stdout)

    def test_json_output_carries_the_conversation_id_and_response(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--json",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["conversation_id"], AG_CONV_NEW)
        self.assertIn("newConversation", json.dumps(payload["response"]))

    def test_doorbell_text_is_the_pointer_plus_subject_and_names_the_role(self) -> None:
        from scripts._adapters import relay

        packet = {
            "packet_id": "h-abc123def456",
            "subject": "Review the seam",
            "body": "A long body that must not travel by default.",
            "from": {"role": "agent-intake-dispatcher", "actor_id": "x::antigravity::ag-main::agent-intake-dispatcher"},
            "to": {"role": "agent-beta"},
            "authority": "approved_plan",
        }
        first = relay._ag_message_text(packet, first=True, full_body=False)
        self.assertIn("h-abc123def456", first)
        self.assertIn("agent-beta", first)
        self.assertIn("Review the seam", first)
        self.assertIn("AGENTS.md", first, "the first message names the files the role activates from")
        self.assertIn(".agents/project_knowledge", first)
        self.assertIn("handoff_channel.py read", first, "the pointer names the read command")
        self.assertNotIn("A long body", first, "the doorbell never carries the body")

        resumed = relay._ag_message_text(packet, first=False, full_body=False)
        self.assertIn("Review the seam", resumed)
        self.assertNotIn("AGENTS.md", resumed, "a resumed conversation is not re-activated")

        whole = relay._ag_message_text(packet, first=False, full_body=True)
        self.assertIn("A long body", whole)


class TestAntigravityPushFailClosed(AntigravityFixture):
    def test_missing_cli_is_refused(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        bare = Path(self.temp_dir) / "barebin"
        bare.mkdir(parents=True, exist_ok=True)
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(path_override=str(bare)),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("agentapi", res.stderr)
        self.assertEqual(self.inbox_count(), 1)

    def test_absent_ls_address_is_refused_before_any_call(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake, ls=False),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("ANTIGRAVITY_LS_ADDRESS", res.stderr)

    def test_nonzero_exit_relays_the_raw_error_without_the_token(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(
            Path(self.temp_dir),
            _ag_spec(stderr=['{"error": "fake agentapi failure"}'], exit_code=1),
        )
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("fake agentapi failure", res.stderr)
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr)
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout)

    def test_garbage_answer_is_refused(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=["this is not json"]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("JSON", res.stderr, "the refusal names the unparseable answer")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr + res.stdout)

    def test_empty_conversation_id_is_refused(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(
            Path(self.temp_dir),
            _ag_spec(stdout=['{"response":{"newConversation":{"conversationId":""}}}']),
        )
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("conversationId", res.stderr, "the refusal names the empty id")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr + res.stdout)

    def test_over_limit_full_body_is_refused_never_truncated(self) -> None:
        packet_id = self.send_packet(body="a" * 8001, actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--full-body",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("8000", res.stderr, "the refusal names the limit")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr + res.stdout)

    def test_a_hanging_cli_is_bounded_by_the_timeout(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(
            Path(self.temp_dir),
            _ag_spec(stdout=[AG_NEW_ANSWER], sleep=6),
        )
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--timeout-seconds", "1",
            ],
            cwd=self.root,
            env=_ag_env(fake),
            timeout=30.0,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("timeout", res.stderr.lower(), "the refusal names the timeout")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr + res.stdout)


class TestAntigravityPushAdversarial(AntigravityFixture):
    def test_each_cmd_metacharacter_in_the_subject_is_refused(self) -> None:
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
        for char in AG_REFUSED_CHARS:
            with self.subTest(char=char):
                for stale in inbox.glob("*.json"):
                    stale.unlink()
                packet_id = self.send_packet(subject=f"Review the {char} seam", actor=AG_ACTOR_DISPATCHER)
                res = _run_cli(
                    [
                        "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                        "--packet", packet_id,
                    ],
                    cwd=self.root,
                    env=_ag_env(fake),
                )
                self.assertEqual(res.returncode, 2, f"char {char!r} must be refused")
                self.assertIn(char, res.stderr, f"the refusal names {char!r}")
                self.assertEqual(self.inbox_count(), 1, "a refusal moves nothing")

    def test_a_newline_in_the_full_body_is_refused(self) -> None:
        packet_id = self.send_packet(body="line one\nline two", actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--full-body",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("newline", res.stderr, "the refusal names the line break")

    def test_a_cyrillic_subject_is_not_refused(self) -> None:
        packet_id = self.send_packet(subject="Проверить шов C11", actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"a Cyrillic subject is not a metacharacter: {res.stderr}")
        self.assertIn(AG_CONV_NEW, res.stdout)

    def test_the_token_never_appears_in_any_output_on_the_success_path(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout)
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr)
        for path in self.root.rglob("*"):
            if path.is_file():
                try:
                    self.assertNotIn(AG_TOKEN_SENTINEL, path.read_text(encoding="utf-8", errors="replace"))
                except (OSError, UnicodeDecodeError):
                    pass


class TestAntigravityPushMonopolyGate(AntigravityFixture):
    """Assignment 9, Lane F2: push enforces antigravity-agentapi provider
    preconditions and dispatcher monopoly (both --from-actor and recorded
    ANTIGRAVITY_CONVERSATION_ID impersonation in route mode)."""

    DISP_CONV = "11111111-1111-4111-8111-111111111111"
    ALPHA_CONV = "22222222-2222-4222-8222-222222222222"
    BOOTSTRAP_CONV = "33333333-3333-4333-8333-333333333333"

    def _write_manage_launch(self) -> None:
        report_dir = self.root / ".agents" / "reports" / AG_INSTALL / "manage"
        report_dir.mkdir(parents=True, exist_ok=True)
        report = {
            "schema_version": "1.0.0",
            "report_type": "manage",
            "project_id": AG_PROJECT,
            "installation_id": AG_INSTALL,
            "harness_id": "antigravity",
            "actor_id": AG_ACTOR_DISPATCHER,
            "run_id": "manage-f2-1",
            "init_run_id": "init-f2-1",
            "created_at": "2026-12-16T07:08:18Z",
            "status": "completed",
            "git_state": {"is_clean": True, "commit_sha": "unknown", "branch": "dev"},
            "scenario": {},
            "roles": {
                "preserved": ["agent-intake-dispatcher", "agent-alpha", "agent-beta"],
                "created": [],
                "adapted": [],
                "archived": [],
            },
            "bindings": {
                "agent-intake-dispatcher": {AG_INSTALL: {"status": "active"}},
                "agent-alpha": {AG_INSTALL: {"status": "active"}},
                "agent-beta": {AG_INSTALL: {"status": "active"}},
            },
            "launch": {
                "binding": "orchestrator-hosted",
                "interaction_mode": "route",
                "models": {
                    "agent-intake-dispatcher": "antigravity/default",
                    "agent-alpha": "antigravity/default",
                },
                "roles": {
                    "agent-intake-dispatcher": {
                        "session_id": self.DISP_CONV,
                        "model": "antigravity/default",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {AG_ACTOR_DISPATCHER}",
                    },
                    "agent-alpha": {
                        "session_id": self.ALPHA_CONV,
                        "model": "antigravity/default",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {AG_ACTOR_ALPHA}",
                    },
                },
            },
        }
        _write_text(report_dir / "manage-f2-1.json", json.dumps(report, indent=2) + "\n")

    def test_non_dispatcher_actor_is_refused(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_ALPHA)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_ALPHA, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2, f"non-dispatcher push must fail closed: {res.stdout}")
        self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
        self.assertIn("agent-intake-dispatcher", res.stderr)

    def test_non_hosted_and_non_antigravity_installations_are_refused(self) -> None:
        _build_ag_repo(self.root, binding="standalone")
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("orchestrator-hosted", res.stderr)

        _build_ag_repo(self.root, harness="zcode", binding="orchestrator-hosted")
        zcode_disp = _ag_actor("agent-intake-dispatcher", "zcode")
        inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
        for stale in inbox.glob("*.json"):
            stale.unlink()
        packet_id2 = self.send_packet(actor=zcode_disp)
        res2 = _run_cli(
            [
                "push", "--from-actor", zcode_disp, "--role", "agent-beta",
                "--packet", packet_id2,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res2.returncode, 2)
        self.assertIn("antigravity", res2.stderr)

    def test_recorded_non_dispatcher_chat_impersonating_dispatcher_is_refused(self) -> None:
        self._write_manage_launch()
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake, conversation_id=self.ALPHA_CONV),
        )
        self.assertEqual(res.returncode, 2, f"recorded role chat impersonation must fail closed: {res.stdout}")
        self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)

    def test_recorded_dispatcher_and_unrecorded_bootstrap_chat_are_admitted(self) -> None:
        self._write_manage_launch()
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        for conv_id in (self.DISP_CONV, self.BOOTSTRAP_CONV):
            with self.subTest(conv_id=conv_id):
                inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
                for stale in inbox.glob("*.json"):
                    stale.unlink()
                packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
                res = _run_cli(
                    [
                        "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                        "--packet", packet_id,
                    ],
                    cwd=self.root,
                    env=_ag_env(fake, conversation_id=conv_id),
                )
                self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
                self.assertIn(AG_CONV_NEW, res.stdout)


class TestAntigravityPushTitleModelAndReadOut(AntigravityFixture):
    """Assignment 10, Lane H1: push --title/--model and read --path-only/--out."""

    def test_push_new_conversation_passes_title_and_model_before_prompt(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        args_log = Path(self.temp_dir) / "args_new.log"
        fake = _fake_ag_dir(
            Path(self.temp_dir),
            _ag_spec(stdout=[AG_NEW_ANSWER], args_log=args_log),
        )
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--title", "Agent Beta", "--model", "flash",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        recorded = args_log.read_text(encoding="utf-8")
        self.assertIn("new-conversation", recorded)
        self.assertIn("--model=flash", recorded)
        self.assertIn("--title=Agent Beta", recorded)
        self.assertLess(recorded.index("--model=flash"), recorded.index("[meta-project handoff]"))
        self.assertLess(recorded.index("--title=Agent Beta"), recorded.index("[meta-project handoff]"))

    def test_push_send_message_passes_title_and_refuses_model(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        args_log = Path(self.temp_dir) / "args_send.log"
        fake = _fake_ag_dir(
            Path(self.temp_dir),
            _ag_spec(stdout=[AG_SEND_ANSWER], args_log=args_log),
        )
        res_ok = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--conversation", AG_CONV_EXISTING,
                "--title", "Agent Beta",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res_ok.returncode, 0, f"stderr={res_ok.stderr}")
        recorded = args_log.read_text(encoding="utf-8")
        self.assertIn("send-message", recorded)
        self.assertIn("--title=Agent Beta", recorded)
        self.assertLess(recorded.index("--title=Agent Beta"), recorded.index(AG_CONV_EXISTING))

        res_bad = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--conversation", AG_CONV_EXISTING,
                "--model", "flash",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res_bad.returncode, 2)
        self.assertIn("HANDOFF_RELAY_REFUSED", res_bad.stderr)
        self.assertIn("--model", res_bad.stderr)

    def test_push_refuses_metacharacters_and_empty_in_title_and_model(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        for flag, bad_val in [
            ("--title", "bad&title"),
            ("--title", "line1\nline2"),
            ("--title", "   "),
            ("--model", "bad|model"),
            ("--model", "   "),
        ]:
            with self.subTest(flag=flag, val=bad_val):
                res = _run_cli(
                    [
                        "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                        "--packet", packet_id, flag, bad_val,
                    ],
                    cwd=self.root,
                    env=_ag_env(fake),
                )
                self.assertEqual(res.returncode, 2, f"{flag}={bad_val!r} must fail closed")
                self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)

    def test_read_path_only_and_out_atomic_lf(self) -> None:
        long_body = "Header\n" + ("Line of large packet content.\n" * 400)
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER, body=long_body)

        res_path = _run_engine_cli(
            ["read", "--role", "agent-beta", "--packet", packet_id, "--path-only"],
            cwd=self.root,
        )
        self.assertEqual(res_path.returncode, 0, f"stderr={res_path.stderr}")
        printed = Path(res_path.stdout.strip())
        self.assertTrue(printed.is_absolute())
        self.assertTrue(printed.is_file())
        self.assertEqual(json.loads(printed.read_text(encoding="utf-8"))["packet_id"], packet_id)

        out_body = self.root / ".agents" / "handoffs" / "agent-beta" / "read_body.md"
        res_out = _run_engine_cli(
            ["read", "--role", "agent-beta", "--packet", packet_id, "--out", str(out_body)],
            cwd=self.root,
        )
        self.assertEqual(res_out.returncode, 0, f"stderr={res_out.stderr}")
        raw_bytes = out_body.read_bytes()
        self.assertNotIn(b"\r\n", raw_bytes)
        self.assertEqual(raw_bytes.decode("utf-8"), long_body)

        out_json = Path(self.temp_dir) / "packet.json"
        res_out_json = _run_engine_cli(
            ["read", "--role", "agent-beta", "--packet", packet_id, "--json", "--out", str(out_json)],
            cwd=self.root,
        )
        self.assertEqual(res_out_json.returncode, 0, f"stderr={res_out_json.stderr}")
        self.assertNotIn(b"\r\n", out_json.read_bytes())
        self.assertEqual(json.loads(out_json.read_text(encoding="utf-8"))["body"], long_body)

        res_conflict = _run_engine_cli(
            [
                "read", "--role", "agent-beta", "--packet", packet_id,
                "--path-only", "--out", str(out_body),
            ],
            cwd=self.root,
        )
        self.assertEqual(res_conflict.returncode, 2)
        self.assertIn("HANDOFF_RELAY_REFUSED", res_conflict.stderr)


class _LoopbackRecorder:
    """In-process stdlib HTTP server mocking Connect ConversationService on 127.0.0.1:0."""

    def __init__(self, handler_fn):
        self.calls: List[Dict[str, Any]] = []
        recorder = self

        class _Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or "0")
                raw = self.rfile.read(length).decode("utf-8") if length else "{}"
                recorder.calls.append({
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": json.loads(raw) if raw else {},
                })
                status, resp_headers, resp_body = handler_fn(self.path, recorder.calls[-1])
                self.send_response(status)
                for hk, hv in resp_headers.items():
                    self.send_header(hk, hv)
                self.end_headers()
                if isinstance(resp_body, str):
                    self.wfile.write(resp_body.encode("utf-8"))
                else:
                    self.wfile.write(json.dumps(resp_body).encode("utf-8"))

            def log_message(self, format, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.address = f"127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)


class TestAntigravityConversationService(AntigravityFixture):
    """Assignment 10, Lane H2: hardened loopback ConversationService client."""

    DISP_CONV = "11111111-1111-4111-8111-111111111111"
    ALPHA_CONV = "22222222-2222-4222-8222-222222222222"

    def _write_manage_launch(self) -> None:
        report_dir = self.root / ".agents" / "reports" / AG_INSTALL / "manage"
        report_dir.mkdir(parents=True, exist_ok=True)
        report = {
            "schema_version": "1.0.0",
            "report_type": "manage",
            "project_id": AG_PROJECT,
            "installation_id": AG_INSTALL,
            "harness_id": "antigravity",
            "actor_id": AG_ACTOR_DISPATCHER,
            "run_id": "manage-h2-1",
            "init_run_id": "init-h2-1",
            "created_at": "2026-12-16T10:00:00Z",
            "status": "completed",
            "git_state": {"is_clean": True, "commit_sha": "unknown", "branch": "dev"},
            "scenario": {},
            "roles": {
                "preserved": ["agent-intake-dispatcher", "agent-alpha"],
                "created": [],
                "adapted": [],
                "archived": [],
            },
            "bindings": {
                "agent-intake-dispatcher": {AG_INSTALL: {"status": "active"}},
                "agent-alpha": {AG_INSTALL: {"status": "active"}},
            },
            "launch": {
                "binding": "orchestrator-hosted",
                "interaction_mode": "route",
                "models": {
                    "agent-intake-dispatcher": "antigravity/default",
                    "agent-alpha": "antigravity/default",
                },
                "roles": {
                    "agent-intake-dispatcher": {
                        "session_id": self.DISP_CONV,
                        "model": "antigravity/default",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {AG_ACTOR_DISPATCHER}",
                    },
                    "agent-alpha": {
                        "session_id": self.ALPHA_CONV,
                        "model": "antigravity/default",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {AG_ACTOR_ALPHA}",
                    },
                },
            },
        }
        _write_text(report_dir / "manage-h2-1.json", json.dumps(report, indent=2) + "\n")

    def test_conv_create_idle_status_update_list_roundtrip_and_token_silence(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/CreateConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "conversation": {
                        "id": "conv-idle-99",
                        "metadata": {"projectId": call["body"].get("projectId", "")},
                        "annotations": {"title": call["body"].get("title", "")},
                        "state": {"runState": "RUN_STATE_IDLE"},
                    }
                }
            if path == "/product.v1.ConversationService/GetConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": call["body"]["conversationId"],
                    "annotations": {"title": "Dev Lead", "archived": False, "tags": ["mp"]},
                    "state": {"runState": "RUN_STATE_IDLE", "updateTime": "2026-12-16T10:00:00Z"},
                }
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": call["body"]["conversationId"],
                    "annotations": call["body"]["annotations"],
                }
            if path == "/product.v1.ConversationService/ListConversations":
                return 200, {"Content-Type": "application/json"}, {
                    "conversations": [{"id": "conv-idle-99", "annotations": {"title": "Dev Lead"}}],
                    "nextPageToken": "",
                }
            return 404, {"Content-Type": "application/json"}, {"error": "unknown"}

        srv = _LoopbackRecorder(handler)
        try:
            env = _ag_env(ls_address=srv.address, project_id="proj-123")
            res_create = _run_cli(
                [
                    "conv-create-idle", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--title", "Dev Lead", "--model", "flash", "--tag", "mp", "--json",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_create.returncode, 0, f"stderr={res_create.stderr}")
            out_create = json.loads(res_create.stdout)
            self.assertEqual(out_create["conversation_id"], "conv-idle-99")
            c0 = srv.calls[0]
            self.assertNotIn("prompt", c0["body"])
            self.assertEqual(c0["body"]["projectId"], "proj-123")
            self.assertEqual(c0["body"]["title"], "Dev Lead")
            self.assertEqual(c0["body"]["model"], "flash")
            self.assertEqual(c0["body"]["tags"], ["mp"])
            self.assertEqual(c0["headers"]["x-antigravity-csrf-token"], AG_TOKEN_SENTINEL)
            self.assertEqual(c0["headers"]["connect-protocol-version"], "1")

            res_status = _run_cli(
                [
                    "conv-status", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--conversation", "conv-idle-99", "--json",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_status.returncode, 0, f"stderr={res_status.stderr}")
            self.assertEqual(json.loads(res_status.stdout)["run_state"], "RUN_STATE_IDLE")

            res_update = _run_cli(
                [
                    "conv-update", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--conversation", "conv-idle-99", "--title", "Renamed", "--archive", "--pin",
                    "--tag", "done", "--json",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_update.returncode, 0, f"stderr={res_update.stderr}")
            ann = srv.calls[2]["body"]["annotations"]
            self.assertEqual(ann, {"title": "Renamed", "archived": True, "pinned": True, "tags": ["done"]})

            res_empty_update = _run_cli(
                [
                    "conv-update", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--conversation", "conv-idle-99",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_empty_update.returncode, 2)
            self.assertIn("HANDOFF_RELAY_REFUSED", res_empty_update.stderr)

            res_list = _run_cli(
                [
                    "conv-list", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--include-archived", "--page-size", "10", "--json",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_list.returncode, 0, f"stderr={res_list.stderr}")
            self.assertEqual(srv.calls[3]["body"]["projectId"], "proj-123")
            self.assertTrue(srv.calls[3]["body"]["includeArchived"])

            res_all = _run_cli(
                [
                    "conv-list", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--all-projects", "--json",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_all.returncode, 0, f"stderr={res_all.stderr}")
            self.assertNotIn("projectId", srv.calls[4]["body"])

            for proc in (res_create, res_status, res_update, res_empty_update, res_list, res_all):
                self.assertNotIn(AG_TOKEN_SENTINEL, proc.stdout)
                self.assertNotIn(AG_TOKEN_SENTINEL, proc.stderr)
        finally:
            srv.close()

    def test_loopback_validation_refuses_non_loopback_and_malformed_addresses(self) -> None:
        bad_addrs = [
            "",
            "example.com:80",
            "8.8.8.8:8080",
            "http://127.0.0.1:80",
            "127.0.0.1@evil.com:80",  # PRIVACY-WAIVE: EMAIL
            "127.0.0.1:80/foo",
            "127.0.0.1:80?x=1",
            "127.0.0.1:99999",
            "127.0.0.1",
        ]
        for bad in bad_addrs:
            with self.subTest(addr=bad):
                res = _run_cli(
                    ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
                    cwd=self.root,
                    env=_ag_env(ls_address=bad),
                )
                self.assertEqual(res.returncode, 2, f"addr={bad!r} must be refused")
                self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
                self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout + res.stderr)

        res_missing_ls = _run_cli(
            ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
            cwd=self.root,
            env=_ag_env(ls=False),
        )
        self.assertEqual(res_missing_ls.returncode, 2)
        self.assertIn("ANTIGRAVITY_LS_ADDRESS", res_missing_ls.stderr)
        self.assertNotIn(AG_TOKEN_SENTINEL, res_missing_ls.stdout + res_missing_ls.stderr)

    def test_http_redirect_is_refused_fail_closed(self) -> None:
        target = _LoopbackRecorder(lambda _p, _c: (200, {}, {"conversations": []}))
        redir = _LoopbackRecorder(
            lambda _p, _c: (
                302,
                {"Location": f"http://{target.address}/steal"},
                {},
            )
        )
        try:
            res = _run_cli(
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
                cwd=self.root,
                env=_ag_env(ls_address=redir.address),
            )
            self.assertEqual(res.returncode, 2)
            self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
            self.assertEqual(len(target.calls), 0, "redirect target must never be contacted")
            self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout + res.stderr)
        finally:
            redir.close()
            target.close()

    def test_missing_token_and_http_error_scrub_secret(self) -> None:
        srv = _LoopbackRecorder(
            lambda _p, _c: (500, {"Content-Type": "text/plain"}, f"boom token={AG_TOKEN_SENTINEL}")
        )
        try:
            res_no_tok = _run_cli(
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
                cwd=self.root,
                env=_ag_env(ls_address=srv.address, token=None),
            )
            self.assertEqual(res_no_tok.returncode, 2)
            self.assertIn("ANTIGRAVITY_CSRF_TOKEN", res_no_tok.stderr)

            res_err = _run_cli(
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
                cwd=self.root,
                env=_ag_env(ls_address=srv.address),
            )
            self.assertEqual(res_err.returncode, 2)
            self.assertIn("HANDOFF_RELAY_REFUSED", res_err.stderr)
            self.assertNotIn(AG_TOKEN_SENTINEL, res_err.stdout + res_err.stderr)
        finally:
            srv.close()

    def test_monopoly_gate_enforced_across_all_conv_commands(self) -> None:
        self._write_manage_launch()
        srv = _LoopbackRecorder(lambda _p, _c: (200, {}, {"conversations": []}))
        try:
            commands = [
                ["conv-create-idle", "--from-actor", AG_ACTOR_ALPHA],
                ["conv-status", "--from-actor", AG_ACTOR_ALPHA, "--conversation", self.DISP_CONV],
                ["conv-update", "--from-actor", AG_ACTOR_ALPHA, "--conversation", self.DISP_CONV, "--archive"],
                ["conv-list", "--from-actor", AG_ACTOR_ALPHA],
            ]
            for cmd in commands:
                with self.subTest(cmd=cmd[0], case="non_dispatcher"):
                    res = _run_cli(cmd, cwd=self.root, env=_ag_env(ls_address=srv.address))
                    self.assertEqual(res.returncode, 2)
                    self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)

            impersonate_cmds = [
                ["conv-create-idle", "--from-actor", AG_ACTOR_DISPATCHER],
                ["conv-status", "--from-actor", AG_ACTOR_DISPATCHER, "--conversation", self.DISP_CONV],
                ["conv-update", "--from-actor", AG_ACTOR_DISPATCHER, "--conversation", self.DISP_CONV, "--archive"],
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
            ]
            for cmd in impersonate_cmds:
                with self.subTest(cmd=cmd[0], case="impersonation"):
                    res = _run_cli(
                        cmd,
                        cwd=self.root,
                        env=_ag_env(ls_address=srv.address, conversation_id=self.ALPHA_CONV),
                    )
                    self.assertEqual(res.returncode, 2)
                    self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)

            self.assertEqual(len(srv.calls), 0, "refused calls must never contact ConversationService")
        finally:
            srv.close()


class TestAntigravityCarrierFailsClosed(AntigravityFixture):
    """Assignment 12, lane C (defects 03 and 04): the loopback carrier fails closed.

    C1 (03): the client builds its opener with an explicit empty proxy handler,
    so an HTTP_PROXY in the environment can never divert a loopback
    ConversationService call — the refusal of redirects stays.
    C2 (04): conv-update, conv-status and conv-list refuse an empty answer
    ({}, an empty body, whitespace) and an answer about another conversation
    id. conv-update reports success only on the response's own confirmation,
    or on a read-back that shows the requested annotations applied —
    otherwise ok is false, the exit code is non-zero, the refusal reason is
    HANDOFF_RELAY_REFUSED, and the requested values are never echoed as
    applied. The CSRF token value is never read, printed or logged here.
    """

    CONV = "33333333-3333-4333-8333-333333333333"
    OTHER = "44444444-4444-4444-8444-444444444444"

    def _echo_handler(self, path, call):
        """Healthy round-trip answers; per-test handlers override single methods."""
        if path == "/product.v1.ConversationService/GetConversation":
            return 200, {"Content-Type": "application/json"}, {
                "id": call["body"]["conversationId"],
                "annotations": {"title": "Dev Lead"},
                "state": {"runState": "RUN_STATE_IDLE"},
            }
        if path == "/product.v1.ConversationService/UpdateConversation":
            return 200, {"Content-Type": "application/json"}, {
                "id": call["body"]["conversationId"],
                "annotations": call["body"]["annotations"],
            }
        if path == "/product.v1.ConversationService/ListConversations":
            return 200, {"Content-Type": "application/json"}, {
                "conversations": [],
                "nextPageToken": "",
            }
        return 404, {"Content-Type": "application/json"}, {"error": "unknown"}

    def _run_status(self, srv, env):
        return _run_cli(
            ["conv-status", "--from-actor", AG_ACTOR_DISPATCHER,
             "--conversation", self.CONV, "--json"],
            cwd=self.root,
            env=env,
        )

    # -- C1 (defect 03): the environment proxy must never take the call --------

    def test_c1_the_loopback_rpc_ignores_http_proxy_env(self) -> None:
        srv = _LoopbackRecorder(self._echo_handler)
        try:
            env = _ag_env(ls_address=srv.address, project_id="proj-123")
            env["HTTP_PROXY"] = "http://127.0.0.1:1"  # unreachable on purpose
            env["http_proxy"] = "http://127.0.0.1:1"
            env["NO_PROXY"] = ""
            env["no_proxy"] = ""
            res = self._run_status(srv, env)
            self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
            self.assertEqual(json.loads(res.stdout)["run_state"], "RUN_STATE_IDLE")
            self.assertEqual(len(srv.calls), 1, "the call must reach the loopback server")
            self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout)
            self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr)
        finally:
            srv.close()

    # -- C2 (defect 04): empty answers are refusals, never successes -----------

    def _assert_refused_with_empty_json(self, res) -> None:
        self.assertNotEqual(res.returncode, 0, f"must refuse, stdout={res.stdout!r}")
        self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
        out = json.loads(res.stdout)
        self.assertIs(out["ok"], False)
        self.assertNotIn("annotations", out, "requested values must not be echoed as applied")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout)
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr)

    def _update(self, srv, env, *extra):
        return _run_cli(
            ["conv-update", "--from-actor", AG_ACTOR_DISPATCHER,
             "--conversation", self.CONV, "--title", "Renamed", "--archive",
             "--pin", "--tag", "done", *extra, "--json"],
            cwd=self.root,
            env=env,
        )

    def test_c2_conv_update_refuses_an_empty_answer_object(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {}
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self._assert_refused_with_empty_json(res)
        finally:
            srv.close()

    def test_c2_conv_update_refuses_an_empty_body(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, ""
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self._assert_refused_with_empty_json(res)
        finally:
            srv.close()

    def test_c2_conv_update_refuses_a_whitespace_body(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, "   "
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self._assert_refused_with_empty_json(res)
        finally:
            srv.close()

    def test_c2_conv_update_refuses_an_answer_about_another_conversation(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": self.OTHER,
                    "annotations": call["body"]["annotations"],
                }
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self._assert_refused_with_empty_json(res)
        finally:
            srv.close()

    def test_c2_conv_update_refuses_an_unconfirmed_change(self) -> None:
        """The answer carries no annotations and the read-back shows an unchanged value."""
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {"id": self.CONV}
            if path == "/product.v1.ConversationService/GetConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": self.CONV,
                    "annotations": {"title": "Old Title", "archived": False},
                    "state": {"runState": "RUN_STATE_IDLE"},
                }
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self._assert_refused_with_empty_json(res)
            self.assertNotIn("Renamed", res.stdout, "the requested title must not be echoed")
        finally:
            srv.close()

    def test_c2_conv_update_confirms_on_readback_and_reports_the_confirmed_annotations(self) -> None:
        requested = {"title": "Renamed", "archived": True, "pinned": True, "tags": ["done"]}
        confirmed = dict(requested, server_note="applied")

        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {"id": self.CONV}
            if path == "/product.v1.ConversationService/GetConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": self.CONV,
                    "annotations": confirmed,
                    "state": {"runState": "RUN_STATE_IDLE"},
                }
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
            out = json.loads(res.stdout)
            self.assertIs(out["ok"], True)
            self.assertEqual(out["confirmation"], "readback")
            self.assertEqual(out["annotations"], confirmed,
                             "the reported annotations are the read-back's, not an echo")
        finally:
            srv.close()

    def test_c2_conv_update_confirms_on_the_response_and_skips_the_readback(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": self.CONV,
                    "annotations": call["body"]["annotations"],
                }
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
            out = json.loads(res.stdout)
            self.assertIs(out["ok"], True)
            self.assertEqual(out["confirmation"], "response")
            self.assertFalse(
                any(c["path"].endswith("GetConversation") for c in srv.calls),
                "a self-confirming answer must not trigger a read-back",
            )
        finally:
            srv.close()

    def test_c2_conv_status_refuses_an_empty_answer(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/GetConversation":
                return 200, {"Content-Type": "application/json"}, {}
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._run_status(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
        finally:
            srv.close()

    def test_c2_conv_status_refuses_an_answer_about_another_conversation(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/GetConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": self.OTHER,
                    "state": {"runState": "RUN_STATE_IDLE"},
                }
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._run_status(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
        finally:
            srv.close()

    def test_c2_conv_list_refuses_an_empty_answer(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/ListConversations":
                return 200, {"Content-Type": "application/json"}, {}
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = _run_cli(
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER, "--json"],
                cwd=self.root,
                env=_ag_env(ls_address=srv.address, project_id="proj-123"),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
        finally:
            srv.close()

    def test_c2_conv_list_accepts_a_valid_empty_selection(self) -> None:
        """An empty selection is a valid answer — it must stay distinguishable."""
        srv = _LoopbackRecorder(self._echo_handler)
        try:
            res = _run_cli(
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER, "--json"],
                cwd=self.root,
                env=_ag_env(ls_address=srv.address, project_id="proj-123"),
            )
            self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
            out = json.loads(res.stdout)
            self.assertIs(out["ok"], True)
            self.assertEqual(out["conversations"], [])
        finally:
            srv.close()


class TestCarrierHelpCanon(HandoffFixtureTest):
    """The carrier's help text is the contract (W13c: moved out of
    TestWatchSubcommand — it drives relay.py, not the engine)."""

    def setUp(self) -> None:
        super().setUp()
        _build_repo(self.root, handoff_relay="enabled")

    def test_conv_create_idle_help_documents_idle_wake_limitation(self):
        res = _run_cli(["conv-create-idle", "--help"], cwd=self.root, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        combined = (res.stdout + res.stderr).lower()
        self.assertIn("--as-user", combined)
        self.assertIn("new-conversation", combined)


class TestCarrierGate(HandoffFixtureTest):
    """The carrier honours the relay gate (W13c: the serve gate pin moved
    here from the engine's TestRelayGate command lists, which now enumerate
    engine commands only — the carrier suite pins the carrier's own gate)."""

    def test_serve_refuses_when_the_relay_is_absent(self) -> None:
        _build_repo(self.root, handoff_relay=_ABSENT)
        res = _run_cli(
            ["serve", "--role", "agent-beta", "--from-actor", ACTOR_BETA],
            cwd=self.root,
        )
        self.assertEqual(
            res.returncode, 2, f"stdout={res.stdout!r} stderr={res.stderr!r}"
        )
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)


if __name__ == "__main__":
    unittest.main()
