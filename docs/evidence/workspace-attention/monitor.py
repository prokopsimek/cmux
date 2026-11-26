"""Replay a sanitized asynchronous question and a positive control on cmux 0.65.2."""
import json
import socketserver
import subprocess
import tempfile
import threading
from pathlib import Path

CLI = "/Applications/cmux.app/Contents/Resources/bin/cmux"
W = "00000000-0000-4000-a000-000000000001"
S = "00000000-0000-4000-a000-000000000002"
TURN = "turn-fixture"
started = threading.Event()
marked = threading.Event()
notifications = []


class Recorder(socketserver.StreamRequestHandler):
    def handle(self):
        for raw in self.rfile:
            line = raw.decode().strip()
            reply = "OK"
            if line.startswith("{"):
                r = json.loads(line)
                result = {}
                if r["method"] == "surface.list":
                    result = {"surfaces": [{"id": S, "ref": S}]}
                    started.set()
                reply = json.dumps({"id": r["id"], "ok": True, "result": result})
            elif line.startswith("notify_target ") or line.startswith("set_status "):
                notifications.append(line)
                if "set_status codex Codex needs input" in line:
                    marked.set()
            self.wfile.write((reply + "\n").encode())


def append(path, records):
    with path.open("a") as f:
        for kind, payload in records:
            f.write(json.dumps({"type": kind, "payload": payload}) + "\n")


with tempfile.TemporaryDirectory(dir="/tmp") as dirname:
    root = Path(dirname)
    socket = str(root / "test.sock")
    transcript = root / "rollout-session-fixture.jsonl"
    questions = [{"title": "Choose a fixture colour?", "options": ["Red", "Blue"]}]
    append(transcript, [
        ("session_meta", {"id": "session-fixture", "cwd": dirname}),
        ("event_msg", {"type": "task_started", "turn_id": TURN}),
        ("response_item", {"type": "function_call", "name": "request_user_input_async",
                           "call_id": "call-async", "arguments": json.dumps({"questions": questions})}),
        ("event_msg", {"type": "item_completed", "turn_id": TURN, "item": {
            "type": "AgentMessage", "id": "call-async", "delivery": "async",
            "phase": "final_answer", "questions": questions}}),
        ("response_item", {"type": "function_call_output", "call_id": "call-async",
                           "output": json.dumps({"accepted": True})}),
    ])
    env = {"PATH": "/usr/bin:/bin", "HOME": dirname, "CFFIXED_USER_HOME": dirname,
           "CMUX_CLI_SENTRY_DISABLED": "1", "CMUX_SOCKET_PATH": socket,
           "CMUX_AGENT_HOOK_STATE_DIR": dirname, "CODEX_HOME": dirname}
    with socketserver.ThreadingUnixStreamServer(socket, Recorder) as srv:
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        cmd = [CLI, "--socket", socket, "--password", "fixture-only", "hooks", "codex", "monitor",
               "--workspace", W, "--surface", S, "--session", "session-fixture",
               "--turn", TURN, "--transcript", str(transcript)]
        p = subprocess.Popen(cmd, cwd=root, env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            # The monitor probes ownership after reading the transcript and
            # synchronously publishing candidate notifications each iteration.
            assert started.wait(8), ("no owner check", p.poll())
            assert notifications == [], notifications
            print("Async request followed by accepted:true: no notification or input status on first monitor scan")
            append(transcript, [("event_msg", {
                "type": "request_user_input", "turn_id": TURN, "call_id": "call-control",
                "questions": [{"id": "control", "header": "Mode", "question": "Choose a fixture mode?"}]
            })])
            assert marked.wait(10), notifications
            assert any(f"notify_target {W} {S} Codex|Waiting|Choose a fixture mode?" in n for n in notifications), notifications
            print("Canonical request in same monitor: notification for the correct workspace and surface, plus needs-input status")
        finally:
            if p.poll() is None:
                p.terminate()
            try:
                p.communicate(timeout=4)
            except subprocess.TimeoutExpired:
                p.kill()
                p.communicate()
            srv.shutdown()
            thread.join()
