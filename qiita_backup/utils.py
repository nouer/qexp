"""
小さなユーティリティ関数群。
"""

from __future__ import annotations

import re


_SLUG_INVALID_CHARS_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_SLUG_TRIM_RE = re.compile(r"(^[._-]+|[._-]+$)")


def slugify_title(title: str, max_length: int = 80) -> str:
    """
    タイトル文字列から、ディレクトリ名に使えるslugを生成する。

    Args:
        title: 元のタイトル。
        max_length: slugの最大長。

    Returns:
        生成されたslug。空文字になる場合もある。
    """
    title = title.strip()
    if not title:
        return ""

    slug = _SLUG_INVALID_CHARS_RE.sub("-", title)
    slug = _SLUG_TRIM_RE.sub("", slug)
    slug = re.sub(r"-{2,}", "-", slug)
    if max_length <= 0:
        return ""
    return slug[:max_length]

