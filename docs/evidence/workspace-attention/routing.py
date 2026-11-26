"""Capture cmux 0.65.2 CLI placement requests on macOS. Run with python3."""
import json
import socketserver
import subprocess
import tempfile
import threading
from pathlib import Path

CLI = "/Applications/cmux.app/Contents/Resources/bin/cmux"
W = "00000000-0000-4000-a000-000000000001"
S = "00000000-0000-4000-a000-000000000002"
G = "00000000-0000-4000-a000-000000000003"
N = "00000000-0000-4000-a000-000000000004"
ORIGIN = {"workspace_id": W, "surface_id": S, "focus": False}
CASES = [
    (["new-workspace"], "workspace.create", ORIGIN),
    (["new-workspace", "--group", G], "workspace.create", {**ORIGIN, "group_id": G}),
    (["new-surface", "--type", "terminal"], "surface.create",
     {"workspace_id": W, "type": "terminal", "focus": False}),
    (["browser", "open", "about:blank"], "browser.open_split",
     {"workspace_id": W, "url": "about:blank", "focus": False}),
]


class Recorder(socketserver.StreamRequestHandler):
    def handle(self):
        for line in self.rfile:
            if not line.lstrip().startswith(b"{") and b"fixture-only" in line:
                self.wfile.write(b"OK\n")
                continue
            request = json.loads(line)
            self.server.calls.append((request["method"], request["params"]))
            response = {"id": request["id"], "ok": True, "result": {"workspace_id": N}}
            self.wfile.write((json.dumps(response) + "\n").encode())


with tempfile.TemporaryDirectory(dir="/tmp") as directory:
    endpoint = str(Path(directory) / "fixture.sock")
    environment = {
        "PATH": "/usr/bin:/bin",
        "CMUX_WORKSPACE_ID": W,
        "CMUX_SURFACE_ID": S,
        "CMUX_SOCKET_PATH": endpoint,
        "CMUX_QUIET": "1",
    }
    with socketserver.UnixStreamServer(endpoint, Recorder) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for args, method, params in CASES:
                server.calls = []
                subprocess.run(
                    [CLI, "--socket", endpoint, "--password", "fixture-only", *args],
                    env=environment, cwd=directory, stdin=subprocess.DEVNULL,
                    capture_output=True, text=True, check=True, timeout=5,
                )
                assert server.calls == [(method, params)], (args, server.calls)
                print("PASS", " ".join(args), method, json.dumps(params, sort_keys=True))
        finally:
            server.shutdown()
            thread.join()
