#!/usr/bin/env python3
"""MCP over stdio, one live call at a time, for an executor that runs shell commands but cannot attach an MCP server.

Gemini in Task mode runs code on its remote
computer, but its custom apps take only a remote MCP URL, so it cannot attach `photocraft-cli mcp`,
`effectcraft-cli mcp` or `filmcraft-cli mcp` directly. This script is the client instead: it keeps ONE server session open in the background,
so the document stays open between calls, and passes ONE tool call per command, written by the model in that command
(WORKFLOW.md §3.2: the model animates and edits inside the tool, call by call).

It deliberately has no batch mode: no file of steps, no arguments read from a file or from stdin, and a live
session refuses a call that arrives less than --min-gap seconds after the previous one ended (a shell loop
or a script feeding calls trips it, and the refusal is logged). Every call is appended to the call log
(time, tool, arguments, result, saved images): that log is a proof file at the gate (WORKFLOW.md §3.2).

Standard library only, Python 3.9+, Linux or macOS (Unix socket).

    # tool check: start the server, initialize, list its tools, stop (setup in stage 01 and the start of each stage)
    python3 mcp_call.py check --server "photocraft-cli mcp --headless --automation-read-root R --automation-write-root W"
    python3 mcp_call.py check --server "effectcraft-cli mcp --headless --automation-read-root R --automation-write-root W"
    python3 mcp_call.py check --server "filmcraft-cli mcp"

    # a working session
    python3 mcp_call.py start --name fx --dir <video>/tmp/mcp --log <video>/scenes/S03/effectcraft-calls.jsonl \
        --images <video>/scenes/S03/renders --server "effectcraft-cli mcp --headless --automation-read-root ... --automation-write-root ..."
    python3 mcp_call.py call --name fx --dir <video>/tmp/mcp TOOL '{"key": "value"}'
    python3 mcp_call.py tools --name fx --dir <video>/tmp/mcp
    python3 mcp_call.py stop --name fx --dir <video>/tmp/mcp

Exit code: 0 ok, 1 a tool error or a refused call, 2 bad arguments, no session, or the server failed.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import queue
import shlex
import socket
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "boldtoon-mcp-call", "version": "2"}


class McpError(Exception):
    pass


class Session:
    """One MCP server process and its JSON-RPC exchange."""

    def __init__(self, argv: list[str], timeout: float, stderr_path: Path | None):
        self.timeout, self.next_id = timeout, 0
        self.lines: "queue.Queue[str | None]" = queue.Queue()
        err = open(stderr_path, "ab") if stderr_path else subprocess.DEVNULL
        try:
            self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
        except OSError as exc:
            raise McpError(f"server did not start: {exc}") from exc
        threading.Thread(target=self._reader, daemon=True).start()
        self.server_info: dict = {}

    def _reader(self) -> None:
        for raw in self.proc.stdout:  # type: ignore[union-attr]
            self.lines.put(raw.decode("utf-8", "replace"))
        self.lines.put(None)

    def _send(self, msg: dict) -> None:
        try:
            self.proc.stdin.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))  # type: ignore[union-attr]
            self.proc.stdin.flush()  # type: ignore[union-attr]
        except (BrokenPipeError, OSError) as exc:
            raise McpError(f"server closed its input: {exc}") from exc

    def request(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        rid = self.next_id
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        self._send(msg)
        deadline = time.monotonic() + self.timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise McpError(f"{method}: no answer within {self.timeout:.0f} s")
            try:
                line = self.lines.get(timeout=left)
            except queue.Empty:
                continue
            if line is None:
                raise McpError(f"{method}: server exited (code {self.proc.poll()})")
            try:
                incoming = json.loads(line)
            except json.JSONDecodeError:
                continue  # stdout should carry only protocol lines; tolerate stray text
            if "method" in incoming:  # a request or notification from the server
                if "id" in incoming:
                    reply = {"result": {}} if incoming["method"] == "ping" else \
                        {"error": {"code": -32601, "message": "method not supported by this client"}}
                    self._send({"jsonrpc": "2.0", "id": incoming["id"], **reply})
                continue
            if incoming.get("id") != rid:
                continue
            if "error" in incoming:
                err = incoming["error"]
                raise McpError(f"{method}: error {err.get('code')}: {err.get('message')}")
            return incoming.get("result", {})

    def initialize(self) -> dict:
        res = self.request("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                          "clientInfo": CLIENT_INFO})
        self.server_info = {"serverInfo": res.get("serverInfo", {}), "protocolVersion": res.get("protocolVersion")}
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return self.server_info

    def list_tools(self) -> list[str]:
        names, cursor = [], None
        while True:
            res = self.request("tools/list", {"cursor": cursor} if cursor else {})
            names += [t.get("name", "?") for t in res.get("tools", [])]
            cursor = res.get("nextCursor")
            if not cursor:
                return names

    def close(self) -> None:
        try:
            self.proc.stdin.close()  # type: ignore[union-attr]
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()


def unpack(result: dict, images: Path | None, stem: str) -> dict:
    texts, saved = [], []
    for i, block in enumerate(result.get("content") or []):
        if block.get("type") == "text":
            texts.append(block.get("text", ""))
        elif block.get("type") == "image" and images is not None:
            ext = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(block.get("mimeType", ""), "bin")
            images.mkdir(parents=True, exist_ok=True)
            path = images / f"{stem}-{i}.{ext}"
            path.write_bytes(base64.b64decode(block.get("data", "")))
            saved.append(str(path))
        else:
            texts.append(f"[{block.get('type')} block not saved]")
    return {"isError": bool(result.get("isError")), "text": "\n".join(texts), "images": saved}


def paths(a) -> tuple[Path, Path]:
    d = Path(a.dir).expanduser().resolve()
    return d / f"{a.name}.sock", d / f"{a.name}.json"


# ---------- background session ----------

def serve(a) -> int:
    sock, meta = paths(a)
    sess = Session(shlex.split(a.server), a.timeout, Path(a.stderr) if a.stderr else None)
    info = sess.initialize()
    log, images = Path(a.log), Path(a.images) if a.images else None
    log.parent.mkdir(parents=True, exist_ok=True)
    state = {"n": 0, "last_end": 0.0}
    lock = threading.Lock()

    def write_log(entry: dict) -> None:
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    write_log({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "event": "start", "server": a.server, **info})

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            req = json.loads(self.rfile.readline() or b"{}")
            with lock:
                out = self.dispatch(req)
            self.wfile.write((json.dumps(out, ensure_ascii=False) + "\n").encode("utf-8"))

        def dispatch(self, req: dict) -> dict:
            op = req.get("op")
            if op == "tools":
                return {"ok": True, "tools": sess.list_tools(), **info}
            if op == "stop":
                threading.Thread(target=server.shutdown, daemon=True).start()
                return {"ok": True}
            if op != "call":
                return {"ok": False, "error": f"unknown op {op}"}
            now, stamp = time.monotonic(), time.strftime("%Y-%m-%d %H:%M:%S")
            gap = now - state["last_end"]
            if state["n"] and gap < a.min_gap:
                write_log({"time": stamp, "event": "refused", "tool": req.get("tool"), "arguments": req.get("arguments"),
                           "reason": f"{gap:.2f} s after the previous call; calls are written live, one at a time"})
                return {"ok": False, "error": f"refused: {gap:.2f} s after the previous call (minimum {a.min_gap} s). "
                                              "No loops or scripts feed this session; write each call yourself."}
            state["n"] += 1
            try:
                res = unpack(sess.request("tools/call", {"name": req["tool"], "arguments": req.get("arguments") or {}}),
                             Path(req["images"]) if req.get("images") else images, f"call{state['n']:04d}")
                entry = {"time": stamp, "event": "call", "n": state["n"], "tool": req["tool"],
                         "arguments": req.get("arguments") or {}, **res}
                write_log(entry)
                return {"ok": not res["isError"], **entry}
            except McpError as exc:
                write_log({"time": stamp, "event": "protocol-error", "tool": req.get("tool"), "error": str(exc)})
                return {"ok": False, "error": str(exc)}
            finally:
                state["last_end"] = time.monotonic()

    if sock.exists():
        sock.unlink()
    server = socketserver.UnixStreamServer(str(sock), Handler)
    meta.write_text(json.dumps({"pid": os.getpid(), "server": a.server, "log": str(log), **info}), encoding="utf-8")
    try:
        server.serve_forever()
    finally:
        sess.close()
        write_log({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "event": "stop"})
        for p in (sock, meta):
            if p.exists():
                p.unlink()
    return 0


def ask(a, req: dict) -> dict:
    sock, _ = paths(a)
    if not sock.exists():
        raise McpError(f"no session '{a.name}' in {a.dir}: run start first")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.connect(str(sock))
        s.sendall((json.dumps(req, ensure_ascii=False) + "\n").encode("utf-8"))
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    return json.loads(buf or b"{}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--name", required=True, help="session name, e.g. ani, film")
    common.add_argument("--dir", required=True, help="folder for the session socket, inside the video folder (tmp/mcp)")

    c = sub.add_parser("check", help="start the server, initialize, list its tools, stop")
    c.add_argument("--server", required=True)
    c.add_argument("--timeout", type=float, default=120)

    for name, extra in (("start", True), ("_serve", True)):
        p = sub.add_parser(name, parents=[common], help="start a background session" if name == "start" else argparse.SUPPRESS)
        p.add_argument("--server", required=True, help="server command line")
        p.add_argument("--log", required=True, help="call log (JSON lines): the proof file")
        p.add_argument("--images", help="folder for image blocks (rendered frames)")
        p.add_argument("--stderr", help="append the server's stderr to this file")
        p.add_argument("--timeout", type=float, default=600, help="seconds per answer (default 600)")
        p.add_argument("--min-gap", type=float, default=2.0, help="refuse a call sooner than this after the last (default 2 s)")

    k = sub.add_parser("call", parents=[common], help="one tool call, written inline")
    k.add_argument("tool")
    k.add_argument("arguments", nargs="?", default="{}", help="a JSON object written inline (no file, no stdin)")
    k.add_argument("--images", help="folder for this call's image blocks")
    sub.add_parser("tools", parents=[common], help="list the session's tools")
    sub.add_parser("stop", parents=[common], help="stop the session")
    a = ap.parse_args()

    try:
        if a.cmd == "check":
            sess = Session(shlex.split(a.server), a.timeout, None)
            try:
                info = sess.initialize().get("serverInfo", {})
                tools = sess.list_tools()
            finally:
                sess.close()
            print(f"ok: {info.get('name', '?')} {info.get('version', '?')}, {len(tools)} tools: {', '.join(tools[:12])}"
                  + (" ..." if len(tools) > 12 else ""))
            return 0 if tools else 1
        if a.cmd == "_serve":
            return serve(a)
        if a.cmd == "start":
            sock, meta = paths(a)
            sock.parent.mkdir(parents=True, exist_ok=True)
            if sock.exists():
                print(f"session '{a.name}' already running ({meta})", file=sys.stderr)
                return 2
            argv = [sys.executable, os.path.abspath(__file__), "_serve"] + sys.argv[2:]
            errlog = open(sock.parent / f"{a.name}.serve.log", "ab")
            subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=errlog, stderr=errlog, start_new_session=True)
            for _ in range(int(a.timeout * 10)):
                if meta.exists():
                    print("started: " + meta.read_text(encoding="utf-8"))
                    return 0
                time.sleep(0.1)
            print(f"session did not start; see {sock.parent / (a.name + '.serve.log')}", file=sys.stderr)
            return 2
        if a.cmd == "call":
            if a.arguments.startswith("@") or a.arguments == "-":
                raise ValueError("arguments are written inline as JSON, not read from a file or stdin")
            args = json.loads(a.arguments)
            if not isinstance(args, dict):
                raise ValueError("arguments must be a JSON object")
            out = ask(a, {"op": "call", "tool": a.tool, "arguments": args,
                          "images": str(Path(a.images).resolve()) if a.images else None})
        else:
            out = ask(a, {"op": a.cmd})
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"bad arguments: {exc}", file=sys.stderr)
        return 2
    except (McpError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if a.cmd == "tools":
        print("\n".join(out.get("tools", [])))
    elif a.cmd == "call":
        if out.get("error"):
            print(out["error"], file=sys.stderr)
        else:
            print(("FAIL " if out.get("isError") else "ok ") + f"#{out.get('n')} {a.tool}"
                  + (f" -> {', '.join(out['images'])}" if out.get("images") else ""))
            if out.get("text"):
                print(out["text"][:4000])
    else:
        print("ok" if out.get("ok") else out.get("error", "failed"))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
