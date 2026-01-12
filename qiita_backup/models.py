"""
データモデル定義。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class QiitaItem:
    """
    Qiitaの記事（Item）を表す最小モデル。

    Attributes:
        item_id: Qiitaのitem ID。
        title: 記事タイトル。
        url: 記事URL。
        body: 記事本文（Markdown）。
        created_at: 作成日時（ISO 8601文字列）。
        updated_at: 更新日時（ISO 8601文字列）。
    """

    item_id: str
    title: str
    url: str
    body: str
    created_at: str
    updated_at: str

