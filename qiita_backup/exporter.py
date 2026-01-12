"""
記事のエクスポート処理。
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from qiita_backup.errors import ExportError
from qiita_backup.markdown_assets import extract_image_urls, filter_http_urls, replace_urls
from qiita_backup.qiita_client import QiitaClient
from qiita_backup.state_store import atomic_write_json, mark_item_status
from qiita_backup.utils import slugify_title


_CONTENT_TYPE_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


def export_item(
    client: QiitaClient,
    user_root_dir: Path,
    item_meta: dict[str, Any],
    state: dict[str, Any],
    *,
    overwrite: bool = False,
    max_item_seconds: float | None = None,
) -> dict[str, Any]:
    """
    1記事をエクスポートする（Markdown取得→画像DL→URL置換→保存→state更新）。

    Args:
        client: QiitaClient。
        user_root_dir: <out>/<user_id> ディレクトリ。
        item_meta: items.json由来のメタ（最低限 id/title/url を含む）。
        state: state.json内容（破壊的に更新して返す）。
        overwrite: 既存の成果物がある場合に上書きするか。

    Returns:
        更新後のstate。
    """
    start_monotonic = time.monotonic()
    if max_item_seconds is not None and max_item_seconds <= 0:
        raise ExportError("max_item_seconds must be positive.")
    item_id = str(item_meta["id"])
    title = str(item_meta.get("title", ""))
    url = str(item_meta.get("url", ""))

    slug = slugify_title(title)
    article_dir_name = f"{item_id}_{slug}" if slug else item_id
    article_dir = user_root_dir / article_dir_name
    images_dir = article_dir / "images"
    article_md = article_dir / "article.md"
    meta_json = article_dir / "meta.json"

    if article_dir.exists() and not overwrite:
        # 既存がある場合は、最低限stateだけ整合させてスキップ可能にする。
        # 完成済み（article.mdが存在）なら exported=true と見なす。
        exported = article_md.exists()
        state = mark_item_status(
            state,
            item_id,
            title=title,
            url=url,
            exported=exported,
            article_dir=article_dir_name,
            markdown_file=str(Path(article_dir_name) / "article.md"),
        )
        # ここでstateを永続化しないと、articles.md上で未エクスポートが残り続ける。
        atomic_write_json(user_root_dir / "state.json", state)
        return state

    article_dir.mkdir(parents=True, exist_ok=True)
    images_dir.mkdir(parents=True, exist_ok=True)

    try:
        markdown = client.download_markdown(url)
    except Exception as exc:  # noqa: BLE001 - エラーメッセージをstateへ残すため
        mark_item_status(state, item_id, title=title, url=url, exported=False, last_error=str(exc))
        raise ExportError(f"Failed to download markdown: {url}") from exc

    _raise_if_item_timed_out(start_monotonic, max_item_seconds)

    image_urls = filter_http_urls(extract_image_urls(markdown))
    url_mapping: dict[str, str] = {}
    images_state: list[dict[str, Any]] = []
    for image_url in image_urls:
        _raise_if_item_timed_out(start_monotonic, max_item_seconds)
        local_rel, local_abs = _decide_image_path(images_dir, image_url)
        try:
            _download_binary(image_url, local_abs)
            url_mapping[image_url] = local_rel
            images_state.append(
                {"source_url": image_url, "local_path": local_rel, "status": "downloaded"}
            )
            _raise_if_item_timed_out(start_monotonic, max_item_seconds)
        except ExportError:
            raise
        except Exception as exc:  # noqa: BLE001
            images_state.append(
                {"source_url": image_url, "local_path": local_rel, "status": f"failed: {exc}"}
            )

    rewritten = replace_urls(markdown, url_mapping)
    article_md.write_text(rewritten, encoding="utf-8")

    meta = {
        "id": item_id,
        "title": title,
        "url": url,
        "created_at": item_meta.get("created_at", ""),
        "updated_at": item_meta.get("updated_at", ""),
    }
    meta_json.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    state = mark_item_status(
        state,
        item_id,
        title=title,
        url=url,
        exported=True,
        article_dir=article_dir_name,
        markdown_file=str(Path(article_dir_name) / "article.md"),
        images=images_state,
    )
    atomic_write_json(user_root_dir / "state.json", state)
    return state


def _download_binary(url: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    response = requests.get(url, timeout=30.0)
    response.raise_for_status()
    path.write_bytes(response.content)


def _decide_image_path(images_dir: Path, url: str) -> tuple[str, Path]:
    """
    URLから保存先（相対パス/絶対パス）を決める。衝突時は連番を付与する。
    """
    parsed = urlparse(url)
    name = Path(parsed.path).name
    if not name:
        name = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]

    stem = Path(name).stem
    suffix = Path(name).suffix
    if not suffix:
        # 拡張子が無い場合はURL由来のハッシュ名にし、実拡張子は後段で推定できる余地を残す
        suffix = _guess_ext_from_url_or_default(url)

    candidate = f"{stem}{suffix}"
    abs_path = images_dir / candidate
    idx = 2
    while abs_path.exists():
        candidate = f"{stem}_{idx}{suffix}"
        abs_path = images_dir / candidate
        idx += 1

    rel = str(Path("images") / candidate)
    return rel, abs_path


def _guess_ext_from_url_or_default(url: str) -> str:
    parsed = urlparse(url)
    name = Path(parsed.path).name
    suffix = Path(name).suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        return ".jpg" if suffix == ".jpeg" else suffix
    return ".bin"


def _raise_if_item_timed_out(start_monotonic: float, max_seconds: float | None) -> None:
    """
    1記事処理の制限時間を超えていたらExportErrorを投げる。
    """
    if max_seconds is None:
        return
    if (time.monotonic() - start_monotonic) > max_seconds:
        raise ExportError(f"Item export timed out (> {max_seconds} seconds).")

