"""
CLIエントリポイント。
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from qiita_backup.errors import ExportError, QiitaApiError, StateError
from qiita_backup.exporter import export_item
from qiita_backup.index_writer import write_articles_index
from qiita_backup.qiita_client import QiitaClient
from qiita_backup.report import build_export_report, format_export_report
from qiita_backup.state_store import StatePaths, atomic_write_json, ensure_initial_state, load_json
from qiita_backup.verify_fix import fix_state_for_existing_markdown, format_verify_report, verify_items


def build_parser() -> argparse.ArgumentParser:
    """
    argparseのパーサを構築する。
    """
    parser = argparse.ArgumentParser(prog="qiita-backup")
    parser.add_argument("user_id", help="QiitaユーザID（例: nouernet）")
    parser.add_argument(
        "--item-id",
        default=None,
        help="単一記事エクスポート: Qiitaの記事ID（例: 790e1b3b07ea9545e436）",
    )
    parser.add_argument("--out", default=".", help="出力先ディレクトリ（デフォルト: カレント）")
    parser.add_argument("--resume", action="store_true", help="途中状態から再開する")
    parser.add_argument("--no-resume", action="store_true", help="再開せず新規に開始する")
    parser.add_argument(
        "--refresh-items",
        action="store_true",
        help="--resume時でも記事一覧（items.json）を再取得して更新する",
    )
    parser.add_argument("--per-page", type=int, default=100, help="APIの1ページ取得件数")
    parser.add_argument("--timeout", type=float, default=20.0, help="HTTPタイムアウト秒")
    parser.add_argument("--sleep", type=float, default=0.0, help="リクエスト間スリープ秒（レート抑制）")
    parser.add_argument("--overwrite", action="store_true", help="既存成果物を上書きする")
    parser.add_argument(
        "--item-timeout-seconds",
        type=float,
        default=180.0,
        help="1記事の処理がこの秒数を超えたら中断しリトライする（デフォルト: 180秒）",
    )
    parser.add_argument(
        "--item-retries",
        type=int,
        default=2,
        help="1記事あたりのリトライ回数（デフォルト: 2）",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="エクスポート状況を検証して未完了/不整合を表示する（エクスポートはしない）",
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="verifyで見つかった未完了/不整合を修復する（失敗箇所のみ再実行）",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """
    CLI本体。

    Returns:
        終了コード（0: 成功、1: 一部失敗、2: 致命的エラー）。
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    user_id = str(args.user_id)
    out_dir = Path(args.out).expanduser().resolve()
    user_root = out_dir / user_id
    paths = StatePaths(user_root_dir=user_root)

    resume = bool(args.resume) and not bool(args.no_resume)
    client = QiitaClient(timeout_seconds=float(args.timeout), sleep_seconds=float(args.sleep))

    user_root.mkdir(parents=True, exist_ok=True)

    try:
        item_id = str(args.item_id) if args.item_id else None
        refresh_items = bool(args.refresh_items)
        if item_id:
            items = _load_or_fetch_single_item(
                client,
                paths,
                user_id=user_id,
                item_id=item_id,
                resume=resume,
                refresh_items=refresh_items,
            )
        else:
            items = _load_or_fetch_items(
                client,
                paths,
                user_id,
                per_page=int(args.per_page),
                resume=resume,
                refresh_items=refresh_items,
            )
        state = _load_or_init_state(paths, user_id, resume=resume)
    except (QiitaApiError, StateError, ValueError) as exc:
        print(f"致命的エラー: {exc}")
        return 2

    # verify/fix モード
    if bool(args.verify):
        rows = verify_items(user_root=user_root, items=items, state=state)
        print(format_verify_report(rows), end="")
        return 0 if all(not r.needs_fix for r in rows) else 1

    if bool(args.fix):
        # fix前の状態を表示
        rows_before = verify_items(user_root=user_root, items=items, state=state)
        print(format_verify_report(rows_before), end="")

        # まず、ローカルにMarkdownがあるのに exported=false の不整合をネットワーク無しで直す
        state = fix_state_for_existing_markdown(user_root=user_root, items=items, state=state)

        # fix後、実際に再実行が必要なものだけを抽出する
        rows_after_state_fix = verify_items(user_root=user_root, items=items, state=state)
        needs_export_ids = {
            r.item_id
            for r in rows_after_state_fix
            if r.needs_fix and (not (r.exported and r.markdown_exists))
        }
        items_to_export = [it for it in items if str(it.get("id", "")) in needs_export_ids]

        # ネットワーク再取得が必要なものだけ再実行（既存ディレクトリがあっても作り直せるようoverwrite）
        state, failures = _export_items(
            client=client,
            user_root=user_root,
            paths=paths,
            items=items_to_export,
            state=state,
            overwrite=True,
            item_timeout_seconds=float(args.item_timeout_seconds),
            item_retries=int(args.item_retries),
        )

        # 最後にインデックスを生成し、verify結果を再表示
        write_articles_index(paths.articles_md, user_id=user_id, items=items, state=state)
        rows_final = verify_items(user_root=user_root, items=items, state=state)
        print(format_verify_report(rows_final), end="")
        return 0 if failures == 0 and all(not r.needs_fix for r in rows_final) else 1

    state, failures = _export_items(
        client=client,
        user_root=user_root,
        paths=paths,
        items=items,
        state=state,
        overwrite=bool(args.overwrite),
        item_timeout_seconds=float(args.item_timeout_seconds),
        item_retries=int(args.item_retries),
    )

    write_articles_index(paths.articles_md, user_id=user_id, items=items, state=state)
    items_source = "APIから取得"
    if resume and paths.items_json.exists() and not refresh_items:
        items_source = "既存の items.json を使用（--resume）"
    if item_id:
        items_source = "item_idで取得"
        if resume and paths.items_json.exists() and not refresh_items:
            items_source = "既存の items.json を使用（--resume）"

    hint = ""
    if resume and (not refresh_items) and (not item_id):
        hint = "全件取得したいのに件数が少ない場合は、--refresh-items を付けて再取得してください。"

    rows = build_export_report(items=items, state=state)
    print(format_export_report(rows, items_source=items_source, hint=hint), end="")
    return 0 if failures == 0 else 1


def _load_or_fetch_items(
    client: QiitaClient,
    paths: StatePaths,
    user_id: str,
    *,
    per_page: int,
    resume: bool,
    refresh_items: bool,
) -> list[dict[str, Any]]:
    if resume and paths.items_json.exists() and not refresh_items:
        raw = load_json(paths.items_json)
        if not isinstance(raw, list):
            raise StateError("items.json must be a list.")
        return [dict(x) for x in raw]

    items = client.list_user_items(user_id, per_page=per_page)
    minimal: list[dict[str, Any]] = []
    for item in items:
        minimal.append(
            {
                "id": item.item_id,
                "title": item.title,
                "url": item.url,
                "created_at": item.created_at,
                "updated_at": item.updated_at,
            }
        )

    atomic_write_json(paths.items_json, minimal)
    return minimal


def _load_or_init_state(paths: StatePaths, user_id: str, *, resume: bool) -> dict[str, Any]:
    if resume and paths.state_json.exists():
        raw = load_json(paths.state_json)
        if not isinstance(raw, dict):
            raise StateError("state.json must be an object.")
        return dict(raw)

    state = ensure_initial_state(user_id)
    atomic_write_json(paths.state_json, state)
    return state


def _load_or_fetch_single_item(
    client: QiitaClient,
    paths: StatePaths,
    *,
    user_id: str,
    item_id: str,
    resume: bool,
    refresh_items: bool,
) -> list[dict[str, Any]]:
    """
    単一記事モード向け: item_idでメタ情報を取得し、items.jsonをその1件で作成する。

    resume時にitems.jsonが存在する場合は、それを優先する（同じitem_idであることは呼び出し元で担保する）。
    """
    if resume and paths.items_json.exists() and not refresh_items:
        raw = load_json(paths.items_json)
        if not isinstance(raw, list):
            raise StateError("items.json must be a list.")
        return [dict(x) for x in raw]

    item = client.get_item(item_id)
    # user_idが指定された前提なのでURLは信頼するが、念のためユーザ一致を軽くチェックする
    if f"/{user_id}/items/" not in item.url:
        raise QiitaApiError("item_id does not belong to the specified user_id (url mismatch).")

    minimal = [
        {
            "id": item.item_id,
            "title": item.title,
            "url": item.url,
            "created_at": item.created_at,
            "updated_at": item.updated_at,
        }
    ]
    atomic_write_json(paths.items_json, minimal)
    return minimal


def _export_items(
    *,
    client: QiitaClient,
    user_root: Path,
    paths: StatePaths,
    items: list[dict[str, Any]],
    state: dict[str, Any],
    overwrite: bool,
    item_timeout_seconds: float,
    item_retries: int,
) -> tuple[dict[str, Any], int]:
    """
    itemsの各要素を順にexportし、更新後のstateと失敗件数を返す。

    全件/単一のどちらもこの関数を再利用する。
    """
    failures = 0
    total = len(items)
    for idx, item in enumerate(items, start=1):
        item_id = str(item.get("id", ""))
        title = str(item.get("title", "")) or item_id
        item_state = state.get("items", {}).get(item_id, {})
        if bool(item_state.get("exported", False)):
            if total > 1:
                _log(f"[{idx}/{total}] SKIP: {title} ({item_id})（既にエクスポート済み）")
            continue

        state, ok = _export_one_with_retry(
            client=client,
            user_root=user_root,
            paths=paths,
            item=item,
            state=state,
            overwrite=overwrite,
            item_timeout_seconds=item_timeout_seconds,
            item_retries=item_retries,
            progress_prefix=f"[{idx}/{total}]",
            show_progress=True,
        )
        if not ok:
            failures += 1

    return state, failures


def _export_one_with_retry(
    *,
    client: QiitaClient,
    user_root: Path,
    paths: StatePaths,
    item: dict[str, Any],
    state: dict[str, Any],
    overwrite: bool,
    item_timeout_seconds: float,
    item_retries: int,
    progress_prefix: str,
    show_progress: bool,
) -> tuple[dict[str, Any], bool]:
    item_id = str(item.get("id", ""))
    title = str(item.get("title", "")) or item_id

    if item_retries < 0:
        raise ValueError("item_retries must be >= 0.")

    max_attempts = 1 + item_retries
    for attempt in range(1, max_attempts + 1):
        if show_progress:
            _log(f"{progress_prefix} START: {title} ({item_id})（試行 {attempt}/{max_attempts}）")

        attempt_start = time.monotonic()
        try:
            state = export_item(
                client,
                user_root,
                item,
                state,
                overwrite=overwrite or (attempt > 1),
                max_item_seconds=item_timeout_seconds,
            )
            elapsed = time.monotonic() - attempt_start
            if show_progress:
                _log(f"{progress_prefix} OK: {title} ({item_id})（{elapsed:.1f}s）")
            return state, True
        except ExportError as exc:
            elapsed = time.monotonic() - attempt_start
            _log(f"失敗: {exc}")
            if show_progress:
                _log(f"{progress_prefix} NG: {title} ({item_id})（{elapsed:.1f}s）")

            # export_item内でstate更新済みの想定だが、念のため保存する
            atomic_write_json(paths.state_json, state)
            if attempt < max_attempts:
                if show_progress:
                    _log(f"{progress_prefix} RETRY: {title} ({item_id})")
                continue
            return state, False

def _log(message: str) -> None:
    ts = datetime.now().isoformat(timespec="seconds")
    print(f"{ts} {message}", flush=True)

