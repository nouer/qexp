"""
Qiita API v2 クライアント。
"""

from __future__ import annotations

import time
from dataclasses import asdict
from typing import Any

import requests

from qiita_backup.errors import QiitaApiError
from qiita_backup.models import QiitaItem


class QiitaClient:
    """
    Qiita API v2を用いて記事一覧/本文を取得するクライアント。

    認証は必須ではない（公開記事の取得を想定）。
    """

    def __init__(
        self,
        base_url: str = "https://qiita.com/api/v2",
        timeout_seconds: float = 20.0,
        sleep_seconds: float = 0.0,
        user_agent: str = "qiita-backup-cli/0.1.0",
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._sleep_seconds = sleep_seconds
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": user_agent})

    def list_user_items(self, user_id: str, per_page: int = 100) -> list[QiitaItem]:
        """
        指定ユーザの記事一覧をページングで全件取得する。

        Args:
            user_id: QiitaユーザID。
            per_page: 1ページあたりの取得件数。

        Returns:
            QiitaItemのリスト（APIの順序のまま）。
        """
        if per_page <= 0:
            raise ValueError("per_page must be positive.")

        items: list[QiitaItem] = []
        page = 1
        while True:
            url = f"{self._base_url}/users/{user_id}/items"
            params = {"page": page, "per_page": per_page}
            payload = self._get_json(url=url, params=params)
            if not isinstance(payload, list):
                raise QiitaApiError("Unexpected response: items must be a list.")
            if not payload:
                break

            for raw in payload:
                items.append(self._parse_item(raw))

            if len(payload) < per_page:
                break

            page += 1

        return items

    def get_item(self, item_id: str) -> QiitaItem:
        """
        item_idで記事を取得する。
        """
        url = f"{self._base_url}/items/{item_id}"
        raw = self._get_json(url=url, params=None)
        return self._parse_item(raw)

    def download_markdown(self, item_url: str) -> str:
        """
        記事URLの末尾に `.md` を付加してMarkdownをダウンロードする。

        Args:
            item_url: 例: https://qiita.com/<user>/items/<item_id>

        Returns:
            Markdown文字列（UTF-8）。
        """
        url = item_url.rstrip("/")
        if not url.endswith(".md"):
            url = url + ".md"

        try:
            response = self._session.get(url, timeout=self._timeout_seconds)
        except requests.RequestException as exc:
            raise QiitaApiError(f"Request failed: {exc}") from exc

        if self._sleep_seconds > 0:
            time.sleep(self._sleep_seconds)

        if response.status_code >= 400:
            raise QiitaApiError(f"HTTP {response.status_code}: {response.text[:200]}")

        response.encoding = "utf-8"
        return response.text

    def serialize_item(self, item: QiitaItem) -> dict[str, Any]:
        """
        QiitaItemをJSON保存向けdictへ変換する。
        """
        return asdict(item)

    def _get_json(self, url: str, params: dict[str, Any] | None) -> Any:
        try:
            response = self._session.get(url, params=params, timeout=self._timeout_seconds)
        except requests.RequestException as exc:
            raise QiitaApiError(f"Request failed: {exc}") from exc

        if self._sleep_seconds > 0:
            time.sleep(self._sleep_seconds)

        if response.status_code >= 400:
            raise QiitaApiError(f"HTTP {response.status_code}: {response.text[:200]}")

        try:
            return response.json()
        except ValueError as exc:
            raise QiitaApiError("Response JSON decode failed.") from exc

    @staticmethod
    def _parse_item(raw: Any) -> QiitaItem:
        if not isinstance(raw, dict):
            raise QiitaApiError("Unexpected response: item must be an object.")

        try:
            item_id = str(raw["id"])
            title = str(raw.get("title", ""))
            url = str(raw.get("url", ""))
            body = str(raw.get("body", ""))
            created_at = str(raw.get("created_at", ""))
            updated_at = str(raw.get("updated_at", ""))
        except KeyError as exc:
            raise QiitaApiError(f"Missing required field: {exc}") from exc

        return QiitaItem(
            item_id=item_id,
            title=title,
            url=url,
            body=body,
            created_at=created_at,
            updated_at=updated_at,
        )

