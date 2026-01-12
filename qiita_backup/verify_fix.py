"""
エクスポートの整合性確認（verify）と再実行（fix）。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from qiita_backup.state_store import atomic_write_json, mark_item_status
from qiita_backup.utils import slugify_title


@dataclass(frozen=True)
class VerifyRow:
    item_id: str
    title: str
    source_url: str
    exported: bool
    markdown_file: str
    markdown_exists: bool
    last_error: str
    needs_fix: bool
    fix_reason: str


def verify_items(user_root: Path, items: list[dict[str, Any]], state: dict[str, Any]) -> list[VerifyRow]:
    """
    items/state/filesystem の整合性を確認し、必要ならfix理由を返す。
    """
    rows: list[VerifyRow] = []
    state_items = state.get("items", {})
    if not isinstance(state_items, dict):
        state_items = {}

    for item in items:
        item_id = str(item.get("id", ""))
        title = str(item.get("title", "")) or item_id
        url = str(item.get("url", ""))

        item_state = state_items.get(item_id, {})
        if not isinstance(item_state, dict):
            item_state = {}

        exported = bool(item_state.get("exported", False))
        markdown_file = str(item_state.get("markdown_file", ""))
        last_error = str(item_state.get("last_error", ""))

        # markdown_file が無い場合は期待パスを計算
        if not markdown_file:
            slug = slugify_title(title)
            article_dir = f"{item_id}_{slug}" if slug else item_id
            markdown_file = str(Path(article_dir) / "article.md")

        md_abs = user_root / markdown_file
        md_exists = md_abs.exists()

        needs_fix = False
        reason = ""
        if exported and not md_exists:
            needs_fix = True
            reason = "stateはexported=trueだが、ローカルのMarkdownが見つからない"
        elif (not exported) and md_exists:
            needs_fix = True
            reason = "ローカルのMarkdownは存在するが、stateがexported=falseのまま"
        elif not exported:
            # まだ未エクスポート or 失敗
            needs_fix = True
            reason = "未エクスポート（exported=false）"
            if last_error:
                reason = f"失敗（last_errorあり）: {last_error}"

        rows.append(
            VerifyRow(
                item_id=item_id,
                title=title,
                source_url=url,
                exported=exported,
                markdown_file=markdown_file,
                markdown_exists=md_exists,
                last_error=last_error,
                needs_fix=needs_fix,
                fix_reason=reason,
            )
        )

    return rows


def fix_state_for_existing_markdown(
    user_root: Path, items: list[dict[str, Any]], state: dict[str, Any]
) -> dict[str, Any]:
    """
    ローカルMarkdownが存在するのに exported=false のものを exported=true に直して state.json に保存する。
    ネットワークアクセス無しで直せる最重要の修復。
    """
    state_items = state.get("items", {})
    if not isinstance(state_items, dict):
        state_items = {}
        state["items"] = state_items

    for item in items:
        item_id = str(item.get("id", ""))
        title = str(item.get("title", "")) or item_id
        url = str(item.get("url", ""))

        item_state = state_items.get(item_id, {})
        if not isinstance(item_state, dict):
            item_state = {}
            state_items[item_id] = item_state

        exported = bool(item_state.get("exported", False))
        markdown_file = str(item_state.get("markdown_file", ""))
        if not markdown_file:
            slug = slugify_title(title)
            article_dir = f"{item_id}_{slug}" if slug else item_id
            markdown_file = str(Path(article_dir) / "article.md")

        md_abs = user_root / markdown_file
        if (not exported) and md_abs.exists():
            mark_item_status(
                state,
                item_id,
                title=title,
                url=url,
                exported=True,
                markdown_file=markdown_file,
            )

    atomic_write_json(user_root / "state.json", state)
    return state


def format_verify_report(rows: list[VerifyRow]) -> str:
    total = len(rows)
    ok = sum(1 for r in rows if (r.exported and r.markdown_exists))
    needs_fix = sum(1 for r in rows if r.needs_fix)
    lines: list[str] = []
    lines.append("### verify結果")
    lines.append(f"- 対象: {total} 件")
    lines.append(f"- OK: {ok} 件（exported=true かつ Markdownあり）")
    lines.append(f"- 要対応: {needs_fix} 件")
    lines.append("")
    for r in rows:
        if not r.needs_fix:
            continue
        lines.append(f"- [FIX] {r.title} ({r.item_id})")
        lines.append(f"  - 理由: {r.fix_reason}")
        lines.append(f"  - 元URL: {r.source_url}")
        lines.append(f"  - markdown: {r.markdown_file}（exists={r.markdown_exists}）")
    return "\n".join(lines) + "\n"

