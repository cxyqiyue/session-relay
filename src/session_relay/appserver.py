"""Bounded stdio JSON-RPC client for the official Codex App Server."""
from collections import deque
import json
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import time

from .core import RelayError, digest, load_json, locked, resume_prompt, save_json, state_dir


class Client:
    def __init__(self, command=None, timeout=90):
        executable = shutil.which("codex") if command is None else None
        if command is None and not executable:
            raise RelayError("Codex CLI not found on PATH. Install and authenticate it normally.")
        self.command = command or [executable, "app-server", "--listen", "stdio://"]
        self.deadline = time.monotonic() + timeout
        self.messages = queue.Queue(maxsize=256)
        self.sequence = 0
        self.pending = deque(maxlen=256)
        self.process = None

    def __enter__(self):
        try:
            self.process = subprocess.Popen(
                self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="strict", bufsize=1, shell=False,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
            )
        except OSError as exc:
            raise RelayError("Cannot start Codex App Server.") from exc
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        try:
            self.request("initialize", {"clientInfo": {"name": "session_relay", "title": "Session Relay", "version": "0.1.0"}})
            self.send({"method": "initialized"})
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def _read(self):
        try:
            while True:
                line = self.process.stdout.readline(4 * 1024 * 1024 + 1)
                if not line:
                    break
                if len(line) > 4 * 1024 * 1024:
                    raise ValueError
                message = json.loads(line)
                if not isinstance(message, dict):
                    raise ValueError
                self.messages.put(message, timeout=1)
        except (ValueError, OSError, UnicodeError, queue.Full):
            pass
        finally:
            try:
                self.messages.put(None, timeout=1)
            except queue.Full:
                pass

    def send(self, value):
        done = threading.Event()
        failed = []

        def write():
            try:
                self.process.stdin.write(json.dumps(value, ensure_ascii=False) + "\n")
                self.process.stdin.flush()
            except (OSError, ValueError) as exc:
                failed.append(exc)
            finally:
                done.set()

        # A hung child can stop draining stdin. Bound writes as well as reads.
        writer = threading.Thread(target=write, daemon=True)
        writer.start()
        if not done.wait(max(0, self.deadline - time.monotonic())):
            raise RelayError("App Server write timed out. Inspect the receipt before retrying.")
        if failed:
            raise RelayError("App Server disconnected. No automatic retry was attempted.") from failed[0]

    def next(self):
        while True:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise RelayError("App Server timed out. Inspect the local receipt before retrying.")
            try:
                message = self.messages.get(timeout=remaining)
            except queue.Empty as exc:
                raise RelayError("App Server timed out. Inspect the local receipt before retrying.") from exc
            if message is None:
                raise RelayError("App Server ended before completion.")
            if "method" in message and "id" in message:
                # Never approve server-initiated tool, permission or authentication requests.
                self.send({"id": message["id"], "error": {"code": -32601, "message": "Interactive requests unsupported by Session Relay"}})
                continue
            return message

    def request(self, method, params):
        self.sequence += 1
        identifier = self.sequence
        self.send({"id": identifier, "method": method, "params": params})
        while True:
            message = self.next()
            if message.get("id") != identifier:
                if "method" in message:
                    if len(self.pending) == self.pending.maxlen:
                        raise RelayError("Too many unexpected App Server notifications.")
                    self.pending.append(message)
                continue
            if "error" in message:
                raise RelayError("App Server rejected a request. Check your installed version and authentication; no retry was attempted.")
            result = message.get("result")
            if not isinstance(result, dict):
                raise RelayError("Unexpected App Server response.")
            return result

    def wait_turn(self, thread_id, turn_id):
        while True:
            message = self.pending.popleft() if self.pending else self.next()
            params = message.get("params", {})
            if not isinstance(params, dict):
                raise RelayError("Unexpected App Server notification shape.")
            if message.get("method") == "turn/completed" and params.get("threadId") == thread_id:
                turn = params.get("turn", {})
                if not isinstance(turn, dict):
                    raise RelayError("Unexpected App Server turn shape.")
                if turn.get("id") == turn_id:
                    if turn.get("status") != "completed":
                        raise RelayError("The new thread did not complete successfully. Inspect its receipt.")
                    return

    def __exit__(self, *_):
        if not self.process:
            return
        if self.process.poll() is None:
            self.process.terminate()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=3)
        self.reader.join(timeout=2)
        self.process.stdin.close()
        self.process.stdout.close()


def identifier(result, key):
    record = result.get(key)
    if not isinstance(record, dict):
        raise RelayError("Unexpected App Server identifier shape.")
    value = record.get("id")
    if not isinstance(value, str) or not value or len(value) > 256:
        raise RelayError("App Server omitted the expected identifier.")
    return value


def start(project, timeout=90, command=None):
    prompt = resume_prompt(project)
    directory = state_dir(project)
    key = digest(prompt)
    receipt_path = directory / ("receipt-" + key + ".json")
    # One project-wide relay at a time; no unbounded autonomous chain.
    with locked(directory / "relay.lock"):
        existing = load_json(receipt_path, {})
        if existing:
            raise RelayError("A receipt already exists for this handoff. Inspect it instead of automatically creating a duplicate thread.")
        receipt = {"handoff_digest": key, "status": "attempting"}
        save_json(receipt_path, receipt)
        try:
            with Client(command=command, timeout=timeout) as client:
                result = client.request("thread/start", {"cwd": str(project), "approvalPolicy": "never", "sandbox": "read-only"})
                thread_id = identifier(result, "thread")
                receipt.update(thread_id=thread_id, status="thread-created")
                save_json(receipt_path, receipt)
                result = client.request("turn/start", {
                    "threadId": thread_id,
                    "input": [{"type": "text", "text": ("仅只读审阅交接内容和必要项目文件，汇报接续计划；不要修改文件、联网、执行项目命令或使用工具发起新的模型请求。\n\n" + prompt)}],
                    "approvalPolicy": "never",
                    "sandboxPolicy": {"type": "readOnly"},
                })
                turn_id = identifier(result, "turn")
                receipt.update(turn_id=turn_id, status="turn-started")
                save_json(receipt_path, receipt)
                client.wait_turn(thread_id, turn_id)
                receipt["status"] = "completed"
        except (RelayError, OSError, ValueError, KeyboardInterrupt):
            receipt["status"] = "uncertain-or-failed"
            save_json(receipt_path, receipt)
            raise
        save_json(receipt_path, receipt)
        return receipt
