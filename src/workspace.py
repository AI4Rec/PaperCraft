"""Workspace management for productized PaperCraft."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


WORKSPACE_ENV_VAR = "PAPERCRAFT_WORKSPACE"
LEGACY_WORKSPACE_ENV_VAR = "MULTIRAG_WORKSPACE"
APP_DIR_NAME = ".papercraft"
WORKSPACE_META_NAME = "workspace.json"


@dataclass(frozen=True)
class WorkspaceInfo:
    name: str
    root: str
    app_dir: str
    agent_provider: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_workspace_root(project_root: Path, override: str | None = None) -> Path:
    raw = (
        override
        or os.environ.get(WORKSPACE_ENV_VAR)
        or os.environ.get(LEGACY_WORKSPACE_ENV_VAR)
    )
    if raw:
        return Path(raw).expanduser().resolve()
    return project_root.resolve()


def set_workspace_env(path: str | Path | None) -> None:
    if path is None:
        os.environ.pop(WORKSPACE_ENV_VAR, None)
        os.environ.pop(LEGACY_WORKSPACE_ENV_VAR, None)
        return
    os.environ[WORKSPACE_ENV_VAR] = str(Path(path).expanduser().resolve())


def workspace_app_dir(workspace_root: Path) -> Path:
    return workspace_root / APP_DIR_NAME


def workspace_meta_path(workspace_root: Path) -> Path:
    return workspace_app_dir(workspace_root) / WORKSPACE_META_NAME


def workspace_exists(workspace_root: Path) -> bool:
    return workspace_meta_path(workspace_root).exists()


def init_workspace(
    workspace_root: Path,
    *,
    name: str | None = None,
    agent_provider: str = "claude_code",
) -> WorkspaceInfo:
    workspace_root = workspace_root.resolve()
    app_dir = workspace_app_dir(workspace_root)
    app_dir.mkdir(parents=True, exist_ok=True)

    for relative in (
        "database/pdf",
        "database/structures",
        "database/chunks",
        "database/index",
        "drafts",
        "evidence",
        "sessions",
        "settings",
    ):
        (app_dir / relative).mkdir(parents=True, exist_ok=True)

    info = WorkspaceInfo(
        name=name or workspace_root.name,
        root=str(workspace_root),
        app_dir=str(app_dir),
        agent_provider=agent_provider,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    workspace_meta_path(workspace_root).write_text(
        json.dumps(info.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return info


def load_workspace_info(workspace_root: Path) -> WorkspaceInfo | None:
    meta = workspace_meta_path(workspace_root)
    if not meta.exists():
        return None
    return WorkspaceInfo(**json.loads(meta.read_text(encoding="utf-8")))
