"""Start and stop the MCP servers that AgentFlow creates itself ("managed" servers).

Each managed server runs as its own Python process on a local port, for
example http://127.0.0.1:9101/mcp. Its settings and process id are kept in
backend/.managed_mcp/<name>.json, so they survive a backend restart.
"""

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
STATE_DIR = BACKEND_DIR / ".managed_mcp"
PORT_RANGE = range(9101, 9200)


def _state_file(name: str) -> Path:
    return STATE_DIR / f"{name}.json"


def read_state(name: str) -> dict:
    path = _state_file(name)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write_state(name: str, state: dict) -> None:
    STATE_DIR.mkdir(exist_ok=True)
    _state_file(name).write_text(json.dumps(state, indent=2), encoding="utf-8")


def port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def pick_free_port(taken: set[int]) -> int:
    for port in PORT_RANGE:
        if port not in taken and port_is_free(port):
            return port
    raise RuntimeError("No free port between 9101 and 9199")


def is_running(name: str) -> bool:
    pid = read_state(name).get("pid")
    if not pid:
        return False
    if sys.platform == "win32":
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True
        ).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def start(name: str, port: int, tools: list[str], wait_s: float = 20.0) -> dict:
    """Start the server process and wait until its port answers."""
    if is_running(name):
        return read_state(name)
    if not port_is_free(port):
        raise RuntimeError(f"Port {port} is already in use")

    STATE_DIR.mkdir(exist_ok=True)
    config_path = STATE_DIR / f"{name}.config.json"
    config_path.write_text(json.dumps({"name": name, "port": port, "tools": tools}), encoding="utf-8")
    log = open(STATE_DIR / f"{name}.log", "a", encoding="utf-8")  # noqa: SIM115 - the child writes to it
    process = subprocess.Popen(
        [sys.executable, "-m", "app.mcp.managed_server", str(config_path)],
        cwd=str(BACKEND_DIR),
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    state = {"pid": process.pid, "port": port, "tools": tools}
    _write_state(name, state)

    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"The server stopped at once. See backend/.managed_mcp/{name}.log")
        if not port_is_free(port):
            return state
        time.sleep(0.3)
    raise RuntimeError(f"The server did not open port {port} in time. See backend/.managed_mcp/{name}.log")


def stop(name: str) -> bool:
    """Stop the server process. Returns True if it was running."""
    state = read_state(name)
    pid = state.get("pid")
    was_running = is_running(name)
    if was_running and pid:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            os.kill(pid, signal.SIGTERM)
    if state:
        state["pid"] = None
        _write_state(name, state)
    return was_running
