"""Offline protocol peer. No network or model access."""
import json
from pathlib import Path
import sys
import time

mode, destination = sys.argv[1:3]


def send(value):
    print(json.dumps(value), flush=True)


for line in sys.stdin:
    request = json.loads(line)
    with Path(destination).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(request) + "\n")
    method = request.get("method")
    if method == "initialize":
        if mode == "timeout":
            time.sleep(5)
        if mode == "disconnect":
            break
        if mode == "invalid":
            print("invalid-json", flush=True)
            continue
        if mode == "error":
            send({"id": request["id"], "error": {"code": -1, "message": "test"}})
        else:
            send({"id": request["id"], "result": {"userAgent": "fake"}})
    elif method == "thread/start":
        if mode == "approval":
            send({"id": "server-approval", "method": "item/commandExecution/requestApproval", "params": {}})
        send({"id": request["id"], "result": {"thread": {"id": "test-thread"}}})
        if mode == "no-read":
            time.sleep(5)
    elif method == "turn/start":
        completed = {"method": "turn/completed", "params": {"threadId": "test-thread", "turn": {
            "id": "test-turn", "status": "failed" if mode == "failed-turn" else "completed"}}}
        if mode == "early":
            send(completed)
        send({"id": request["id"], "result": {"turn": {"id": "test-turn"}}})
        if mode != "early":
            send(completed)
