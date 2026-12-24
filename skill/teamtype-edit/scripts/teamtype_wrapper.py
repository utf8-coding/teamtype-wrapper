#!/usr/bin/env python3
"""Read a local Teamtype workspace and edit it as a Teamtype v0.9.3 editor."""

import argparse
import json
import os
import platform
import re
import selectors
import stat
import subprocess
import sys
import threading
import time
from contextlib import ExitStack, nullcontext
from pathlib import Path


MAX_TEXT = 2 * 1024 * 1024
MAX_FRAME = 16 * MAX_TEXT
INTERNAL = {".git", ".teamtype", ".ethersync"}
NON_LF = "\r\v\f\x85\u2028\u2029"


class TeamtypeError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _root(root):
    cwd = Path.cwd() if root is None else Path(root).expanduser().resolve()
    candidates = [cwd] if root is not None else [cwd, *cwd.parents]
    for candidate in candidates:
        marker = candidate / ".teamtype"
        if not marker.is_symlink() and marker.is_dir() and not (
                os.name == 'nt' and marker.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            return candidate
    raise TeamtypeError("workspace_not_found", "Set --root to a Teamtype workspace.")


def _windows_read(root, pp):
    resolved_root = root.resolve(strict=True)
    current = resolved_root
    for name in pp.parts:
        reserved = os.path.isreserved(name) if hasattr(os.path, 'isreserved') else Path(name).is_reserved()
        if name.casefold() in INTERNAL or ':' in name or name.endswith((' ', '.')) or reserved:
            raise TeamtypeError('invalid_path', 'Choose a regular project file.')
        current /= name
        info = current.lstat()
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise TeamtypeError('invalid_path', 'Links and junctions are not project files.')
    resolved = current.resolve(strict=True)
    parts = resolved.relative_to(resolved_root).parts
    if not stat.S_ISREG(info.st_mode) or any(name.casefold() in INTERNAL for name in parts):
        raise TeamtypeError('invalid_path', 'Choose an existing regular project file.')
    with resolved.open('rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise TeamtypeError('invalid_path', 'The file changed while opening it.')
        return stream.read(MAX_TEXT + 1)


def _read(root, path):
    pp = Path(path)
    if pp.anchor or not pp.parts or any(p == ".." or p in INTERNAL for p in pp.parts):
        raise TeamtypeError("invalid_path", "Use a relative file path inside the Teamtype workspace.")
    try:
        if os.name == 'nt':
            data = _windows_read(root, pp)
        else:
            data = _unix_read(root, pp)
    except (OSError, ValueError) as exc:
        raise TeamtypeError("unreadable_file", str(exc)) from exc
    if len(data) > MAX_TEXT or b"\0" in data:
        raise TeamtypeError("unsupported_text", "Expected a UTF-8 text file of at most 2 MiB.")
    try:
        return data.decode("utf-8"), (root / pp).as_uri()
    except UnicodeDecodeError as exc:
        raise TeamtypeError("unsupported_text", "Expected a UTF-8 text file.") from exc


def _unix_read(root, pp):
    with ExitStack() as stack:
        folder = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        stack.callback(os.close, folder)
        for part in pp.parts[:-1]:
            folder = os.open(part, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY, dir_fd=folder)
            stack.callback(os.close, folder)
        fd = os.open(pp.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise TeamtypeError("invalid_path", "Choose an existing regular file.")
            return stream.read(MAX_TEXT + 1)


def read_file(path, *, root=None):
    """Return the content currently on disk in the local workspace."""
    return _read(_root(root), path)[0]


def _lf_text(text):
    return not any(char in text for char in NON_LF + "\0")


def _teamtype_binary():
    bundled = Path(__file__).resolve().parent / "bin" / "teamtype"
    if sys.platform.startswith("linux") and platform.machine() == "x86_64" and bundled.is_file():
        return str(bundled)
    return "teamtype"


def _position(content, offset):
    return {"line": content.count("\n", 0, offset),
            "character": offset - content.rfind("\n", 0, offset) - 1}


def _offset(content, position):
    line, character = position["line"], position["character"]
    lines = content.split("\n")
    if not 0 <= line < len(lines) or not 0 <= character <= len(lines[line]):
        raise TeamtypeError("invalid_delta", "Teamtype returned a position outside the document.")
    return sum(len(item) + 1 for item in lines[:line]) + character


class Editor:
    def __init__(self, process, reader, uri, content, timeout):
        self.process = process
        self.reader = reader
        self.uri = uri
        self.content = content
        self.timeout = timeout
        self.inbox = bytearray()
        self.message_id = 0
        self.editor_revision = 0
        self.daemon_revision = 0

    def _receive(self, deadline):
        while True:
            if time.monotonic() >= deadline:
                raise TeamtypeError("timeout", "Teamtype request timed out.")
            header_end = self.inbox.find(b"\r\n\r\n")
            if header_end > 8192 or (header_end < 0 and len(self.inbox) > 8192):
                raise TeamtypeError("protocol_error", "Invalid Teamtype response header.")
            if header_end >= 0:
                header = self.inbox[:header_end].split(b"\r\n")
                lengths = [line.partition(b":")[2].strip() for line in header
                           if line.partition(b":")[0].lower() == b"content-length"]
                if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 9:
                    raise TeamtypeError("protocol_error", "Invalid Teamtype Content-Length header.")
                length = int(lengths[0])
                if length > MAX_FRAME:
                    raise TeamtypeError("protocol_error", "Teamtype response exceeds the size limit.")
                start = header_end + 4
                end = start + length
                if len(self.inbox) >= end:
                    data = self.inbox[start:end]
                    del self.inbox[:end]
                    message = json.loads(data)
                    if not isinstance(message, dict) or ("error" in message and not isinstance(message["error"], dict)):
                        raise TeamtypeError("protocol_error", "Invalid Teamtype response object.")
                    return message
            remaining = deadline - time.monotonic()
            if remaining <= 0 or (self.reader is not None and not self.reader.select(remaining)):
                raise TeamtypeError("timeout", "Teamtype request timed out.")
            chunk = os.read(self.process.stdout.fileno(), 65536)
            if not chunk:
                raise TeamtypeError("disconnected", "Teamtype closed the connection.")
            self.inbox.extend(chunk)

    def _remote_edit(self, params):
        if params["uri"] != self.uri or params["revision"] != self.editor_revision:
            return
        changes = []
        for op in params["delta"]:
            start = _offset(self.content, op["range"]["start"])
            end = _offset(self.content, op["range"]["end"])
            changes.append((start, end, op["replacement"]))
        next_start = len(self.content)
        for start, end, replacement in sorted(changes, reverse=True):
            if end > next_start or start > end:
                raise TeamtypeError("invalid_delta", "Teamtype returned overlapping or reversed ranges.")
            self.content = self.content[:start] + replacement + self.content[end:]
            next_start = start
        self.daemon_revision += 1

    def request(self, method, **params):
        self.message_id += 1
        request_id = self.message_id
        payload = json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method,
                              "params": {"uri": self.uri, **params}}).encode()
        frame = f"Content-Length: {len(payload)}\r\n\r\n".encode() + payload
        deadline = time.monotonic() + self.timeout
        if self.reader is None:
            # Windows select() only accepts sockets. Closing the local client interrupts
            # blocked pipe reads and writes without stopping the project daemon.
            timer = threading.Timer(self.timeout, self.process.kill)
            timer.start()
            try:
                self.process.stdin.write(frame)
                self.process.stdin.flush()
                return self._response(deadline, method, request_id)
            finally:
                timer.cancel()
        with selectors.DefaultSelector() as writer:
            fd = self.process.stdin.fileno()
            writer.register(fd, selectors.EVENT_WRITE)
            view = memoryview(frame)
            while view:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not writer.select(remaining):
                    raise TeamtypeError("timeout", "Could not send Teamtype request within the timeout.")
                view = view[os.write(fd, view[:4096]):]
        return self._response(deadline, method, request_id)

    def _response(self, deadline, method, request_id):
        while True:
            message = self._receive(deadline)
            if message.get("id") == request_id:
                if "error" in message:
                    raise TeamtypeError("rpc_error", str(message["error"].get("message", "Request rejected")))
                if method == "replaceOnce" and message.get("result") in ("already_applied", "unchanged"):
                    return message["result"]
                if message.get("result") != "success":
                    raise TeamtypeError("protocol_error", "Unexpected Teamtype request result.")
                return
            if message.get("method") == "edit":
                try:
                    self._remote_edit(message["params"])
                except (KeyError, TypeError, IndexError) as exc:
                    raise TeamtypeError("protocol_error", "Invalid Teamtype edit notification.") from exc

    def barrier(self):
        # v0.9.3 sends the open/edit notifications before handling the next request.
        self.request("cursor", ranges=[])

    def replace(self, old_text, new_text, operation_id=None):
        if not _lf_text(self.content):
            raise TeamtypeError("unsupported_text", "Editing requires LF line endings and UTF-8 text.")
        if operation_id is not None:
            # The actor checks the durable receipt before searching for old_text.
            # A retry may arrive after other editors have changed the anchor.
            try:
                result = self.request("replaceOnce", operationId=operation_id,
                                      old_text=old_text, new_text=new_text)
            except (TeamtypeError, OSError, ValueError) as exc:
                if isinstance(exc, TeamtypeError) and exc.code == "rpc_error":
                    if str(exc) in {"text_not_found", "ambiguous_match", "unsupported_text"}:
                        raise TeamtypeError(str(exc), str(exc)) from exc
                    raise
                raise TeamtypeError("result_unknown", "Retry the same operation_id on the same daemon.") from exc
            return result or "applied"
        start = self.content.find(old_text)
        if start == -1:
            raise TeamtypeError("text_not_found", "The current document does not contain old_text.")
        if self.content.find(old_text, start + 1) != -1:
            raise TeamtypeError("ambiguous_match", "old_text matches more than once. Include more context.")
        if old_text == new_text:
            return "unchanged"
        end = start + len(old_text)
        delta = [{"range": {"start": _position(self.content, start),
                             "end": _position(self.content, end)}, "replacement": new_text}]
        expected = self.content[:start] + new_text + self.content[end:]
        if len(expected.encode("utf-8")) > MAX_TEXT:
            raise TeamtypeError("unsupported_text", "The edited file would exceed 2 MiB.")
        self.content = expected
        self.editor_revision += 1
        try:
            self.request("edit", revision=self.daemon_revision, delta=delta)
        except (TeamtypeError, OSError, ValueError) as exc:
            if isinstance(exc, TeamtypeError) and exc.code == "rpc_error":
                raise
            raise TeamtypeError("result_unknown", "Re-read the document before retrying the edit.") from exc
        try:
            self.barrier()
        except (TeamtypeError, OSError, ValueError) as exc:
            raise TeamtypeError("applied_check_failed", "Teamtype acknowledged the edit. Re-read before editing again.") from exc
        return "applied" if self.content == expected else "applied_with_concurrent_changes"


def edit_file(path, old_text, new_text, *, root=None, teamtype=None, timeout=8, operation_id=None):
    """Replace exactly one match using the running local Teamtype daemon."""
    if not isinstance(old_text, str) or not isinstance(new_text, str) or not old_text:
        raise TeamtypeError("invalid_text", "Provide nonempty old_text and a string new_text.")
    if operation_id is not None and (not isinstance(operation_id, str)
                                     or not 1 <= len(operation_id.encode()) <= 128):
        raise TeamtypeError("invalid_operation_id", "Use a stable operation_id of 1 to 128 bytes.")
    for text in (old_text, new_text):
        if not _lf_text(text) or len(text.encode("utf-8")) > MAX_TEXT:
            raise TeamtypeError("unsupported_text", "Use UTF-8 text with LF line endings and at most 2 MiB.")
    workspace = _root(root)
    try:
        content, uri = _read(workspace, path)
    except TeamtypeError as exc:
        if operation_id is None or not isinstance(exc.__cause__, FileNotFoundError):
            raise
        # replaceOnce checks its durable receipt before looking up a deleted file.
        # Preserve the original lexical URI so replays use the original fingerprint.
        content, uri = '', (workspace / path).as_uri()
    if not _lf_text(content):
        raise TeamtypeError("unsupported_text", "Editing requires LF line endings.")
    socket_path = workspace / ".teamtype" / "socket"
    ready = socket_path.is_file() if os.name == 'nt' else socket_path.is_socket()
    if socket_path.is_symlink() or not ready:
        raise TeamtypeError("daemon_unavailable", "Start teamtype join in the local workspace first.")
    teamtype = teamtype or _teamtype_binary()
    version = subprocess.run([teamtype, "--version"], cwd=workspace, check=True,
                             capture_output=True, text=True, timeout=timeout)
    if not re.match(r"^teamtype (?:0\.9\.3|0\.1\.\d+(?:_alpha|_beta|_canary)?)(?:\s|$)", version.stdout):
        raise TeamtypeError("unsupported_version", "Expected Teamtype 0.9.3 or the 0.1 fork.")
    with subprocess.Popen([teamtype, "client"], cwd=workspace, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        with (nullcontext() if os.name == 'nt' else selectors.DefaultSelector()) as reader:
            if reader is not None:
                os.set_blocking(process.stdin.fileno(), False)
                reader.register(process.stdout, selectors.EVENT_READ)
            editor = Editor(process, reader, uri, content, timeout)
            opened = False
            try:
                # replaceOnce checks the receipt before opening any buffer. In
                # particular, a replay must never flush stale text on close.
                if operation_id is None:
                    editor.request("open", content=content)
                    opened = True
                    editor.barrier()
                result = editor.replace(old_text, new_text, operation_id)
            except (OSError, ValueError) as exc:
                raise TeamtypeError("protocol_error", str(exc)) from exc
            finally:
                if opened:
                    try:
                        editor.request("close")
                    except (TeamtypeError, OSError, ValueError):
                        # An edit acknowledgement still records the result if close fails.
                        pass
                if process.poll() is None:
                    process.terminate()
        return {"status": result, "path": str(path)}


def main():
    if os.name == 'nt':
        sys.stdin.reconfigure(encoding='utf-8-sig')
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="Teamtype workspace root")
    parser.add_argument("--teamtype", help="Teamtype executable (defaults to the bundled Linux binary or PATH)")
    parser.add_argument("operation", choices=["read_file", "edit_file"])
    parser.add_argument("path", nargs="?", help="Relative path for read_file")
    args = parser.parse_args()
    try:
        supplied = {"path": args.path} if args.path is not None else json.load(sys.stdin)
        if args.operation == "read_file" and isinstance(supplied, dict) and supplied.keys() == {"path"}:
            result = {"path": supplied["path"], "content": read_file(**supplied, root=args.root)}
        elif args.operation == "edit_file" and isinstance(supplied, dict) and supplied.keys() in (
                {"path", "old_text", "new_text"}, {"path", "old_text", "new_text", "operation_id"}):
            result = edit_file(**supplied, root=args.root, teamtype=args.teamtype)
        else:
            raise TeamtypeError("invalid_arguments", "Provide the operation's JSON object on stdin.")
    except (TeamtypeError, OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
        code = exc.code if isinstance(exc, TeamtypeError) else "client_error"
        print(json.dumps({"error": code, "message": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
