"""
記事一覧（articles.md）を生成する。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def write_articles_index(
    path: Path,
    user_id: str,
    items: list[dict[str, Any]],
    state: dict[str, Any],
) -> None:
    """
    articles.md を生成する。

    Args:
        path: 出力先ファイルパス（<user_root>/articles.md）。
        user_id: QiitaユーザID。
        items: items.json相当（出現順のリスト）。
        state: state.json相当。
    """
    lines: list[str] = []
    lines.append(f"### {user_id} の記事一覧")
    lines.append("")

    state_items = state.get("items", {})
    for item in items:
        item_id = str(item.get("id", ""))
        title = str(item.get("title", "")) or item_id
        url = str(item.get("url", ""))
        item_state = state_items.get(item_id, {})
        md_rel = item_state.get("markdown_file", "")
        exported = bool(item_state.get("exported", False))

        if exported and md_rel:
            lines.append(f"- [{title}]({md_rel})  （元: {url}）")
        else:
            lines.append(f"- {title}  （未エクスポート / 元: {url}）")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

