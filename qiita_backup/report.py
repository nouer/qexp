"""
エクスポート結果の表示用レポート生成。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ExportReportRow:
    item_id: str
    title: str
    exported: bool
    article_md: str
    source_url: str
    images_total: int
    images_ok: int
    images_failed: int
    last_error: str


def build_export_report(items: list[dict[str, Any]], state: dict[str, Any]) -> list[ExportReportRow]:
    """
    items.json相当とstate.json相当から、表示用のレポート行を組み立てる。
    """
    rows: list[ExportReportRow] = []
    state_items = state.get("items", {}) if isinstance(state, dict) else {}
    if not isinstance(state_items, dict):
        state_items = {}

    for item in items:
        item_id = str(item.get("id", ""))
        title = str(item.get("title", "")) or item_id
        source_url = str(item.get("url", ""))

        item_state = state_items.get(item_id, {})
        if not isinstance(item_state, dict):
            item_state = {}

        exported = bool(item_state.get("exported", False))
        article_md = str(item_state.get("markdown_file", ""))
        last_error = str(item_state.get("last_error", ""))

        images = item_state.get("images", [])
        if not isinstance(images, list):
            images = []

        images_total = len(images)
        images_ok = 0
        images_failed = 0
        for img in images:
            if not isinstance(img, dict):
                continue
            status = str(img.get("status", ""))
            if status == "downloaded":
                images_ok += 1
            elif status.startswith("failed:"):
                images_failed += 1

        rows.append(
            ExportReportRow(
                item_id=item_id,
                title=title,
                exported=exported,
                article_md=article_md,
                source_url=source_url,
                images_total=images_total,
                images_ok=images_ok,
                images_failed=images_failed,
                last_error=last_error,
            )
        )

    return rows


def format_export_report(
    rows: list[ExportReportRow],
    *,
    items_source: str = "",
    hint: str = "",
) -> str:
    """
    レポート行を人間向けテキストとして整形する。
    """
    ok = sum(1 for r in rows if r.exported)
    ng = len(rows) - ok
    lines: list[str] = []
    lines.append("### エクスポート結果")
    if items_source:
        lines.append(f"- 一覧ソース: {items_source}")
    lines.append(f"- 対象: {len(rows)} 件")
    lines.append(f"- 成功: {ok} 件")
    lines.append(f"- 失敗: {ng} 件")
    if hint:
        lines.append(f"- ヒント: {hint}")
    lines.append("")

    for r in rows:
        status = "OK" if r.exported else "NG"
        lines.append(f"- [{status}] {r.title} ({r.item_id})")
        lines.append(f"  - 元URL: {r.source_url}")
        if r.exported and r.article_md:
            lines.append(f"  - ローカルMarkdown: {r.article_md}")
        if r.images_total > 0:
            lines.append(
                f"  - 画像: {r.images_ok}/{r.images_total}（失敗 {r.images_failed}）"
            )
        if (not r.exported) and r.last_error:
            lines.append(f"  - エラー: {r.last_error}")

    return "\n".join(lines) + "\n"

