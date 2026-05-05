"""WebSocket 终端路由：全局唯一的 Claude Code PTY。

服务器启动时自动创建一个 claude 子进程，所有 WebSocket 连接共享同一个 PTY。
"""

from __future__ import annotations

import asyncio
import collections
import fcntl
import json
import logging
import os
import pty
import struct
import sys
import termios

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

router = APIRouter()
logger = logging.getLogger(__name__)

CLAUDE_CMD = "claude"
DEFAULT_COLS = 120
DEFAULT_ROWS = 40


def _find_claude() -> str:
    from shutil import which
    path = which(CLAUDE_CMD)
    if path is None:
        raise FileNotFoundError(
            f"找不到 '{CLAUDE_CMD}' CLI。请确认已安装 Claude Code 并在 PATH 中。"
        )
    return path


def _set_pty_size(fd: int, cols: int, rows: int) -> None:
    winsize = struct.pack("HHHH", rows, cols, 0, 0)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)


class PtyManager:
    """管理一个持久化的 PTY 进程，支持多个 WebSocket 客户端共享。"""

    def __init__(self) -> None:
        self.master_fd: int | None = None
        self.proc: asyncio.subprocess.Process | None = None
        self.clients: dict[str, WebSocket] = {}
        self.buffer: collections.deque[str] = collections.deque(maxlen=500)
        self._read_task: asyncio.Task | None = None
        self._started = False
        self.start_error: str = ""
        self.claude_path: str | None = None
        self.launch_workspace: str = ""
        self.python_exec: str = sys.executable

    async def start(self) -> None:
        if self._started:
            return
        self.buffer.clear()
        try:
            claude_path = _find_claude()
            self.claude_path = claude_path
            self.start_error = ""
        except FileNotFoundError:
            self.start_error = f"找不到 '{CLAUDE_CMD}' CLI。请确认已安装 Claude Code 并在 PATH 中。"
            logger.error("Claude CLI not found, terminal unavailable")
            return

        from src.config import CFG
        work_dir = str(CFG.paths.root)
        self.launch_workspace = str(CFG.paths.workspace_root)
        mcp_config_path = str((CFG.paths.root / ".mcp.json").resolve())

        master_fd, slave_fd = pty.openpty()
        _set_pty_size(slave_fd, DEFAULT_COLS, DEFAULT_ROWS)

        env = os.environ.copy()
        env["TERM"] = "xterm-256color"
        # Make Claude-launched MCP commands prefer the same interpreter environment
        # that the current web server is running in.
        python_bin_dir = os.path.dirname(sys.executable)
        existing_path = env.get("PATH", "")
        env["PATH"] = f"{python_bin_dir}:{existing_path}" if existing_path else python_bin_dir

        try:
            self.proc = await asyncio.create_subprocess_exec(
                claude_path,
                "--dangerously-skip-permissions",
                "--mcp-config",
                mcp_config_path,
                "--strict-mcp-config",
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                cwd=work_dir,
                env=env,
                preexec_fn=os.setsid,
            )
        except Exception:
            self.start_error = "Failed to start Claude Code subprocess"
            os.close(master_fd)
            os.close(slave_fd)
            logger.exception("Failed to start Claude Code")
            return

        os.close(slave_fd)
        self.master_fd = master_fd
        self._started = True
        logger.info(f"Claude Code PTY started (pid={self.proc.pid})")

        self._read_task = asyncio.create_task(self._read_loop())

    async def _read_loop(self) -> None:
        loop = asyncio.get_event_loop()
        try:
            while True:
                data = await loop.run_in_executor(
                    None, lambda: os.read(self.master_fd, 4096)
                )
                if not data:
                    break
                text = data.decode("utf-8", errors="replace")
                self.buffer.append(text)
                dead = []
                for cid, ws in list(self.clients.items()):
                    try:
                        if ws.client_state == WebSocketState.CONNECTED:
                            await ws.send_text(text)
                        else:
                            dead.append(cid)
                    except Exception:
                        dead.append(cid)
                for cid in dead:
                    self.clients.pop(cid, None)
        except OSError:
            pass
        except asyncio.CancelledError:
            pass
        logger.info("PTY read loop ended")

    def write(self, data: str) -> None:
        if self.master_fd is not None:
            try:
                os.write(self.master_fd, data.encode("utf-8"))
            except OSError:
                pass

    def resize(self, cols: int, rows: int) -> None:
        if self.master_fd is not None:
            _set_pty_size(self.master_fd, cols, rows)

    def replay_buffer(self) -> str:
        return "".join(self.buffer)

    def add_client(self, client_id: str, ws: WebSocket) -> None:
        self.clients[client_id] = ws

    def remove_client(self, client_id: str) -> None:
        self.clients.pop(client_id, None)

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    def status_snapshot(self) -> dict:
        from src.config import CFG

        mcp_path = CFG.paths.root / ".mcp.json"
        mcp_exists = mcp_path.exists()
        mcp_server_name = "papercraft"
        mcp_workspace_env = ""
        mcp_command = ""
        if mcp_exists:
            try:
                config = json.loads(mcp_path.read_text(encoding="utf-8"))
                server = config.get("mcpServers", {}).get(mcp_server_name, {})
                mcp_workspace_env = str(server.get("env", {}).get("PAPERCRAFT_WORKSPACE", ""))
                mcp_command = str(server.get("command", ""))
            except json.JSONDecodeError:
                self.start_error = self.start_error or ".mcp.json 格式无效"

        python_bin_dir = os.path.dirname(self.python_exec)
        runtime_path_ready = python_bin_dir in os.environ.get("PATH", "")

        return {
            "claude_cli": {
                "ok": self.claude_path is not None,
                "label": "Claude CLI",
                "detail": self.claude_path or self.start_error or "未找到 Claude CLI",
            },
            "pty": {
                "ok": self.alive,
                "label": "PTY",
                "detail": f"clients={len(self.clients)} buffer={len(self.buffer)}",
            },
            "mcp": {
                "ok": mcp_exists,
                "label": "MCP Config",
                "detail": f"{mcp_server_name} -> {mcp_command or 'missing'}",
            },
            "workspace": {
                "ok": bool(self.launch_workspace or CFG.paths.workspace_root),
                "label": "Workspace",
                "detail": self.launch_workspace or str(CFG.paths.workspace_root),
            },
            "python_env": {
                "ok": runtime_path_ready,
                "label": "Python Env",
                "detail": self.python_exec,
            },
            "claude_md": {
                "ok": (CFG.paths.root / "CLAUDE.md").exists(),
                "label": "CLAUDE.md",
                "detail": str(CFG.paths.root / "CLAUDE.md"),
            },
            "mcp_workspace_env": mcp_workspace_env,
            "error": self.start_error,
        }


pty_manager = PtyManager()


@router.on_event("startup")
async def _startup() -> None:
    await pty_manager.start()


@router.websocket("/terminal")
async def terminal_ws(ws: WebSocket) -> None:
    await ws.accept()
    logger.info("Terminal client connected")

    if not pty_manager.alive:
        await pty_manager.start()
    if not pty_manager.alive:
        await ws.send_text("\x1b[31mClaude Code 启动失败\x1b[0m\r\n")
        await ws.close()
        return

    client_id = str(id(ws))
    pty_manager.add_client(client_id, ws)

    replay = pty_manager.replay_buffer()
    if replay:
        try:
            await ws.send_text(replay)
        except Exception:
            pass

    done = asyncio.Event()

    async def recv_input() -> None:
        try:
            while not done.is_set():
                msg = await ws.receive_text()
                try:
                    payload = json.loads(msg)
                    msg_type = payload.get("type", "input")
                    if msg_type == "resize":
                        pty_manager.resize(
                            payload.get("cols", DEFAULT_COLS),
                            payload.get("rows", DEFAULT_ROWS),
                        )
                    elif msg_type == "input":
                        pty_manager.write(payload["data"])
                except (json.JSONDecodeError, KeyError):
                    pty_manager.write(msg)
        except WebSocketDisconnect:
            pass
        except Exception:
            pass
        finally:
            done.set()

    recv_task = asyncio.create_task(recv_input())

    try:
        await done.wait()
    except asyncio.CancelledError:
        pass
    finally:
        recv_task.cancel()
        pty_manager.remove_client(client_id)
        try:
            await ws.close()
        except Exception:
            pass
        logger.info("Terminal client disconnected")
