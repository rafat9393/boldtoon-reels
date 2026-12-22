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
    # an edit and the look at it in one command: after an edit that worked, one read-only render (render_frame, or
    # render_preview in PhotoCraft) with these arguments, saved and logged as a call of its own
    python3 mcp_call.py call --name fx --dir <video>/tmp/mcp TOOL '{...}' --look '{"times": [0.8, 1.2], "max_side": 960}'
    python3 mcp_call.py tools --name fx --dir <video>/tmp/mcp
    python3 mcp_call.py stop --name fx --dir <video>/tmp/mcp

    # an earlier answer, whole, from the call log by its entry number (the number after # in the call's first line)
    python3 mcp_call.py show --log <video>/scenes/S03/effectcraft-calls.jsonl 12

What a call prints. Every answer is printed whole, never cut, and stays whole in the call log:
- an answer that is JSON (edits, reads and failures alike): `ok #N tool: ` or `FAIL #N tool: ` and the answer on one line,
  with only the spaces and line breaks between JSON tokens taken out. Nothing inside a string changes (Arabic stays as
  letters, as the tool wrote it), and numbers and keys keep their exact text: the line is checked to parse to the same
  value, key by key and number by number, and if it does not, the answer prints as the tool gave it.
- an answer that carries warnings, a note, skipped, missing or unpainted items names them in its first line: (note).
- an answer that is not JSON prints as the tool gave it.
A call whose answer says its output is not whole prints FAIL partial and exits 1, though the tool itself answered without
an error: a PhotoCraft command_batch with failed steps (it is not atomic: the steps before the failed one stay applied),
an EffectCraft file.import whose errors list is not empty (a file that did not come in), an EffectCraft render queue item
whose status is Failed, and FilmCraft's offlineMedia (missing media drawn as a placeholder).

Exit code: 0 ok, 1 a tool error, a partial output or a refused call, 2 bad arguments, no session, or the server failed.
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
FLAGS = ("warning", "warnings", "note", "skipped", "missing", "unpainted")   # keys a tool uses to say something needs a look
JSON_SPACE = " \t\n\r"   # the only whitespace JSON allows between tokens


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

    def tool_specs(self) -> list[dict]:
        specs, cursor = [], None
        while True:
            res = self.request("tools/list", {"cursor": cursor} if cursor else {})
            specs += res.get("tools", [])
            cursor = res.get("nextCursor")
            if not cursor:
                return specs

    def list_tools(self) -> list[str]:
        return [t.get("name", "?") for t in self.tool_specs()]

    def close(self) -> None:
        try:
            self.proc.stdin.close()  # type: ignore[union-attr]
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()


def partial(result: dict, text: str) -> list[str]:
    """What a successful answer says was left out of its output, read from the structured content and from JSON in the
    text, at any depth: the call succeeded, but its work, picture or file is not whole.
    - PhotoCraft command_batch: {completed, failed, results}; it stops at the first error and keeps the steps before it
      (server.rs: "Not an atomic transaction: earlier successful steps stay applied").
    - EffectCraft file.import: {items, comps, errors, warnings}; a file that failed is in errors, the call still succeeds.
    - EffectCraft renderQueue.render: {rendering, items}; an item that failed has statusLabel "Failed".
    - FilmCraft: offlineMedia, missing media drawn as a placeholder."""
    found: list[str] = []

    def walk(v) -> None:
        if isinstance(v, dict):
            if isinstance(v.get("failed"), int) and v["failed"] > 0 and isinstance(v.get("results"), list):
                bad = [i + 1 for i, r in enumerate(v["results"]) if isinstance(r, dict) and r.get("ok") is False]
                found.append(f"failed: batch step(s) {', '.join(map(str, bad)) or '?'} failed; the steps before stayed applied "
                             "(read the answer, render_preview, and go on from the failed step)")
            if isinstance(v.get("errors"), list) and v["errors"] and "items" in v:
                found.append("errors: " + "; ".join(str(x) for x in v["errors"][:5]))
            if v.get("statusLabel") == "Failed":
                found.append(f"render failed: {v.get('compName') or v.get('outputPath') or 'a render queue item'}")
            if isinstance(v.get("offlineMedia"), list) and v["offlineMedia"]:
                names = ", ".join(str(m.get("name") or m.get("path") or m) if isinstance(m, dict) else str(m)
                                  for m in v["offlineMedia"][:5])
                found.append(f"offlineMedia: drawn as a placeholder: {names}")
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(result.get("structuredContent"))
    for block in result.get("content") or []:
        chunks = [block.get("text", "")] if block.get("type") == "text" else []
        try:
            walk(json.loads(chunks[0])) if chunks else None   # a JSON answer, compact or indented
            continue
        except json.JSONDecodeError:
            pass
        for chunk in chunks[0].split("\n") if chunks else []:   # JSON lines inside a longer text
            chunk = chunk.strip()
            if chunk.startswith(("{", "[")):
                try:
                    walk(json.loads(chunk))
                except json.JSONDecodeError:
                    pass
    return sorted(set(found))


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
    text = "\n".join(texts)
    out = {"isError": bool(result.get("isError")), "text": text, "images": saved}
    if "structuredContent" in result:   # kept whole: a tool may answer with it alone
        out["structured"] = result["structuredContent"]
        if not text.strip():
            out["text"] = json.dumps(result["structuredContent"], ensure_ascii=False)
    gaps = partial(result, text)
    if gaps:
        out["partial"] = gaps
    return out


def parsed(text: str):
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None


def flagged(out: dict) -> list[str]:
    """The keys in an answer by which the tool says something needs a look (FLAGS, non-empty, at any depth)."""
    found: set[str] = set()

    def walk(v) -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                if k in FLAGS and x not in (None, False, 0, "", [], {}):
                    found.add(k)
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(out.get("structured"))
    walk(parsed(out.get("text") or ""))
    return sorted(found)


def minify(text: str) -> str:
    """The JSON text with the whitespace between its tokens taken out, character by character: what is inside a string
    (spaces, tabs, escapes, Arabic letters) and the text of every number stays exactly as the tool wrote it."""
    out, in_str, esc = [], False, False
    for ch in text:
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
            out.append(ch)
        elif ch not in JSON_SPACE:
            out.append(ch)
    return "".join(out)


def exact(text: str):
    """The JSON value with nothing lost in reading it: keys in order with repeats kept, and numbers as their own text."""
    return json.loads(text, object_pairs_hook=lambda pairs: ("obj", pairs),
                      parse_float=lambda t: ("num", t), parse_int=lambda t: ("num", t), parse_constant=lambda t: ("num", t))


def one_line(text: str) -> str | None:
    """The whole answer on one line when it is JSON over several lines, checked to read back to the same value; None when
    the answer is not JSON, already one line, or would not read back the same (it then prints as the tool gave it)."""
    body = text.strip()
    if not body or "\n" not in body:
        return None
    try:
        whole = exact(body)
    except (json.JSONDecodeError, ValueError):
        return None
    line = minify(body)
    try:
        return line if exact(line) == whole else None
    except (json.JSONDecodeError, ValueError):
        return None


def entry_text(e: dict) -> str:
    return e.get("text") or ""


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
    state = {"n": 0, "last_end": 0.0, "calls": 0}
    lock = threading.Lock()

    def write_log(entry: dict) -> None:
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    state["n"] = last_number(log)   # numbers go on across sessions on one log, so #N names one answer and one image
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
            if op not in ("call", "look"):
                return {"ok": False, "error": f"unknown op {op}"}
            now, stamp = time.monotonic(), time.strftime("%Y-%m-%d %H:%M:%S")
            gap = now - state["last_end"]
            if op == "look":       # the picture of the edit just made: a render, which changes nothing
                if not state.get("render"):
                    names = sess.list_tools()
                    state["render"] = next((t for t in ("render_frame", "render_preview") if t in names), None)
                if not state["render"]:
                    return {"ok": False, "error": "this server has no render_frame or render_preview"}
                req = {**req, "tool": state["render"]}
            elif state["calls"] and gap < a.min_gap:
                write_log({"time": stamp, "event": "refused", "tool": req.get("tool"), "arguments": req.get("arguments"),
                           "reason": f"{gap:.2f} s after the previous call; calls are written live, one at a time"})
                return {"ok": False, "error": f"refused: {gap:.2f} s after the previous call (minimum {a.min_gap} s). "
                                              "No loops or scripts feed this session; write each call yourself."}
            state["n"] += 1
            state["calls"] += 1
            try:
                res = unpack(sess.request("tools/call", {"name": req["tool"], "arguments": req.get("arguments") or {}}),
                             Path(req["images"]) if req.get("images") else images, f"call{state['n']:04d}")
                entry = {"time": stamp, "event": "call", "n": state["n"], "tool": req["tool"],
                         "arguments": req.get("arguments") or {}, **res}
                write_log(entry)
                return {"ok": not res["isError"] and not res.get("partial"), **entry}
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


def log_entries(log: Path) -> list[dict]:
    out = []
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def last_number(log: Path) -> int:
    return max((e["n"] for e in log_entries(log) if e.get("event") == "call" and isinstance(e.get("n"), int)), default=0)


def show(a) -> int:
    hits = [e for e in log_entries(Path(a.log)) if e.get("event") == "call" and e.get("n") == a.number]
    if not hits:
        print(f"no call #{a.number} in {a.log}", file=sys.stderr)
        return 2
    e = hits[-1]
    status = "FAIL" if e.get("isError") or e.get("partial") else "ok"
    print(f"{status} #{e['n']} {e.get('tool')} at {e.get('time')}  arguments: "
          + json.dumps(e.get("arguments") or {}, ensure_ascii=False, separators=(",", ":")))
    if e.get("images"):
        print("images: " + ", ".join(e["images"]))
    for gap in e.get("partial", []):
        print(f"FAIL partial: {gap}")
    if entry_text(e):
        print(entry_text(e))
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


def print_call(out: dict) -> None:
    """One answer, whole (see «What a call prints» above)."""
    if out.get("error"):
        print(out["error"], file=sys.stderr)
        return
    failed = out.get("isError") or out.get("partial")
    flags = flagged(out)
    head = ("FAIL " if failed else "ok ") + f"#{out.get('n')} {out.get('tool')}" \
        + (f" -> {', '.join(out['images'])}" if out.get("images") else "") + (f" ({', '.join(flags)})" if flags else "")
    for gap in out.get("partial", []):   # the tool said ok, but its output is not whole
        head += f"\nFAIL partial: {gap}"
    text = out.get("text") or ""
    line = one_line(text)
    if line is not None:     # JSON: the whole answer on one line
        print(f"{head}: {line}")
    elif text.strip() and "\n" not in text.strip() and not out.get("partial"):
        print(f"{head}: {text.strip()}")
    else:                    # not JSON over several lines, or nothing: as the tool gave it
        print(head)
        if text:
            print(text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--name", required=True, help="session name, e.g. pc, fx, film")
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
    k.add_argument("--look", help="after an edit that worked, one render with these JSON arguments, in the same command")
    w = sub.add_parser("show", help="print an earlier answer whole from the call log, by its entry number")
    w.add_argument("--log", required=True, help="the session's call log")
    w.add_argument("number", type=int, help="the entry number, as after # in the call's first line")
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
        if a.cmd == "show":
            return show(a)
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
            look = json.loads(a.look) if a.look else None
            if not isinstance(args, dict) or not (look is None or isinstance(look, dict)):
                raise ValueError("arguments must be a JSON object")
            folder = str(Path(a.images).resolve()) if a.images else None
            out = ask(a, {"op": "call", "tool": a.tool, "arguments": args, "images": folder})
            if look is not None and out.get("ok"):
                print_call(out)
                out = ask(a, {"op": "look", "arguments": look, "images": folder})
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
        print_call(out)
    else:
        print("ok" if out.get("ok") else out.get("error", "failed"))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
