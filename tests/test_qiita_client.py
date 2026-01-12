import responses
import pytest

from qiita_backup.errors import QiitaApiError
from qiita_backup.qiita_client import QiitaClient
from qiita_backup.models import QiitaItem


@responses.activate
def test_list_user_items_paging() -> None:
    client = QiitaClient()
    base = "https://qiita.com/api/v2"
    responses.get(
        f"{base}/users/u/items",
        json=[{"id": "1", "title": "t1", "url": "https://qiita.com/u/items/1", "body": "", "created_at": "c", "updated_at": "u"}],
        match=[responses.matchers.query_param_matcher({"page": "1", "per_page": "1"})],
        status=200,
    )
    responses.get(
        f"{base}/users/u/items",
        json=[],
        match=[responses.matchers.query_param_matcher({"page": "2", "per_page": "1"})],
        status=200,
    )
    items = client.list_user_items("u", per_page=1)
    assert [i.item_id for i in items] == ["1"]


@responses.activate
def test_list_user_items_per_page_validation() -> None:
    client = QiitaClient()
    try:
        client.list_user_items("u", per_page=0)
    except ValueError as exc:
        assert "per_page" in str(exc)
    else:
        raise AssertionError("Expected ValueError")


@responses.activate
def test_download_markdown_appends_md() -> None:
    client = QiitaClient()
    responses.get("https://qiita.com/u/items/1.md", body="# hi\n", status=200)
    assert client.download_markdown("https://qiita.com/u/items/1") == "# hi\n"


@responses.activate
def test_download_markdown_http_error() -> None:
    client = QiitaClient()
    responses.get("https://qiita.com/u/items/1.md", body="nope", status=404)
    try:
        client.download_markdown("https://qiita.com/u/items/1")
    except QiitaApiError as exc:
        assert "HTTP 404" in str(exc)
    else:
        raise AssertionError("Expected QiitaApiError")


@responses.activate
def test_list_user_items_unexpected_payload_type() -> None:
    client = QiitaClient()
    responses.get(
        "https://qiita.com/api/v2/users/u/items",
        json={"bad": True},
        match=[responses.matchers.query_param_matcher({"page": "1", "per_page": "100"})],
        status=200,
    )
    try:
        client.list_user_items("u", per_page=100)
    except QiitaApiError as exc:
        assert "items must be a list" in str(exc)
    else:
        raise AssertionError("Expected QiitaApiError")


@responses.activate
def test_get_item_success() -> None:
    client = QiitaClient()
    responses.get(
        "https://qiita.com/api/v2/items/1",
        json={"id": "1", "title": "t", "url": "u", "body": "b", "created_at": "c", "updated_at": "u"},
        status=200,
    )
    item = client.get_item("1")
    assert item.item_id == "1"


@responses.activate
def test_get_item_http_error() -> None:
    client = QiitaClient()
    responses.get("https://qiita.com/api/v2/items/1", body="nope", status=500)
    try:
        _ = client.get_item("1")
    except QiitaApiError as exc:
        assert "HTTP 500" in str(exc)
    else:
        raise AssertionError("Expected QiitaApiError")


@responses.activate
def test_get_item_invalid_json() -> None:
    client = QiitaClient()
    responses.get(
        "https://qiita.com/api/v2/items/1",
        body="not-json",
        headers={"Content-Type": "application/json"},
        status=200,
    )
    try:
        _ = client.get_item("1")
    except QiitaApiError as exc:
        assert "JSON decode" in str(exc)
    else:
        raise AssertionError("Expected QiitaApiError")


def test_parse_item_errors() -> None:
    client = QiitaClient()
    try:
        _ = client._parse_item([])  # type: ignore[arg-type]
    except QiitaApiError as exc:
        assert "item must be an object" in str(exc)
    else:
        raise AssertionError("Expected QiitaApiError")

    try:
        _ = client._parse_item({"title": "t"})  # missing id
    except QiitaApiError as exc:
        assert "Missing required field" in str(exc)
    else:
        raise AssertionError("Expected QiitaApiError")


def test_serialize_item() -> None:
    client = QiitaClient()
    item = QiitaItem(item_id="1", title="t", url="u", body="b", created_at="c", updated_at="u")
    d = client.serialize_item(item)
    assert d["item_id"] == "1"


def test_download_markdown_request_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    import requests

    client = QiitaClient()

    def boom(*_args: object, **_kwargs: object) -> object:
        raise requests.RequestException("nope")

    monkeypatch.setattr(client._session, "get", boom)
    with pytest.raises(QiitaApiError):
        _ = client.download_markdown("https://qiita.com/u/items/1")


def test_get_json_request_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    import requests

    client = QiitaClient()

    def boom(*_args: object, **_kwargs: object) -> object:
        raise requests.RequestException("nope")

    monkeypatch.setattr(client._session, "get", boom)
    with pytest.raises(QiitaApiError):
        _ = client.get_item("1")


@responses.activate
def test_sleep_is_called(monkeypatch: pytest.MonkeyPatch) -> None:
    import qiita_backup.qiita_client as mod

    calls = {"n": 0}

    def fake_sleep(_sec: float) -> None:
        calls["n"] += 1

    monkeypatch.setattr(mod.time, "sleep", fake_sleep)

    client = QiitaClient(sleep_seconds=0.01)

    # _get_json 経由（2リクエスト）
    base = "https://qiita.com/api/v2"
    responses.get(
        f"{base}/users/u/items",
        json=[
            {"id": "1", "title": "t1", "url": "https://qiita.com/u/items/1", "body": "", "created_at": "c", "updated_at": "u"}
        ],
        match=[responses.matchers.query_param_matcher({"page": "1", "per_page": "1"})],
        status=200,
    )
    responses.get(
        f"{base}/users/u/items",
        json=[],
        match=[responses.matchers.query_param_matcher({"page": "2", "per_page": "1"})],
        status=200,
    )
    _ = client.list_user_items("u", per_page=1)

    # download_markdown 経由（1リクエスト）
    responses.get("https://qiita.com/u/items/1.md", body="# hi\n", status=200)
    _ = client.download_markdown("https://qiita.com/u/items/1")

    assert calls["n"] == 3

