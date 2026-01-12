"""
再開のための状態（state.json）管理。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from qiita_backup.errors import StateError


@dataclass(frozen=True)
class StatePaths:
    """
    ユーザルート配下の状態ファイルパス群。
    """

    user_root_dir: Path

    @property
    def items_json(self) -> Path:
        return self.user_root_dir / "items.json"

    @property
    def state_json(self) -> Path:
        return self.user_root_dir / "state.json"

    @property
    def articles_md(self) -> Path:
        return self.user_root_dir / "articles.md"


def load_json(path: Path) -> Any:
    """
    JSONを読み込む。
    """
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise StateError(f"Failed to read JSON: {path}") from exc
    except json.JSONDecodeError as exc:
        raise StateError(f"Invalid JSON: {path}") from exc


def atomic_write_json(path: Path, obj: Any) -> None:
    """
    JSONを原子的に書き込む（一時ファイル→リネーム）。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    data = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)
    try:
        tmp_path.write_text(data + "\n", encoding="utf-8")
        tmp_path.replace(path)
    except OSError as exc:
        raise StateError(f"Failed to write JSON: {path}") from exc


def ensure_initial_state(user_id: str) -> dict[str, Any]:
    """
    state.jsonの初期構造を返す（未保存）。
    """
    return {"version": 1, "user_id": user_id, "items": {}}


def mark_item_status(
    state: dict[str, Any],
    item_id: str,
    *,
    title: str,
    url: str,
    exported: bool | None = None,
    article_dir: str | None = None,
    markdown_file: str | None = None,
    images: list[dict[str, Any]] | None = None,
    last_error: str | None = None,
) -> dict[str, Any]:
    """
    state内の指定記事の状態を更新して返す。
    """
    items = state.setdefault("items", {})
    item_state = items.setdefault(item_id, {})
    item_state["title"] = title
    item_state["url"] = url
    if exported is not None:
        item_state["exported"] = exported
    if article_dir is not None:
        item_state["article_dir"] = article_dir
    if markdown_file is not None:
        item_state["markdown_file"] = markdown_file
    if images is not None:
        item_state["images"] = images
    if last_error is not None:
        item_state["last_error"] = last_error
    elif "last_error" in item_state and exported is True:
        item_state.pop("last_error", None)
    return state

