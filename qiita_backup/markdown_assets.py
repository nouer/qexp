"""
Markdown内の画像URL抽出と置換。
"""

from __future__ import annotations

import re
from collections.abc import Iterable


_INLINE_IMAGE_RE = re.compile(
    r"!\[[^\]]*]\(\s*(?P<url><[^>]+>|[^)\s]+)(?:\s+\"[^\"]*\")?\s*\)"
)


def extract_image_urls(markdown: str) -> list[str]:
    """
    Markdown本文からインライン画像URLを抽出する。

    対象:
        ![alt](URL)
        ![alt](<URL>)
        ![alt](URL "title")

    Args:
        markdown: Markdown本文。

    Returns:
        出現順で重複を除いたURLリスト。
    """
    urls: list[str] = []
    seen: set[str] = set()
    for match in _INLINE_IMAGE_RE.finditer(markdown):
        raw_url = match.group("url").strip()
        url = raw_url[1:-1] if raw_url.startswith("<") and raw_url.endswith(">") else raw_url
        if url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def replace_urls(markdown: str, url_mapping: dict[str, str]) -> str:
    """
    Markdown本文中のURL文字列を、指定の置換マップで置き換える。

    注意:
        現状はURL文字列の単純置換。本文中に同一URLが複数の用途で出る場合も置換される。

    Args:
        markdown: 元Markdown本文。
        url_mapping: {元URL: 置換後URL}。

    Returns:
        置換後Markdown本文。
    """
    out = markdown
    for src, dst in url_mapping.items():
        out = out.replace(src, dst)
    return out


def filter_http_urls(urls: Iterable[str]) -> list[str]:
    """
    http/httpsのみを残す。
    """
    return [u for u in urls if u.startswith("http://") or u.startswith("https://")]

