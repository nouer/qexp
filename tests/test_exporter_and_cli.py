from pathlib import Path

import responses
import pytest

from qiita_backup.cli import _export_one_with_retry, main
from qiita_backup.exporter import _decide_image_path, _guess_ext_from_url_or_default, export_item
from qiita_backup.state_store import StatePaths
from qiita_backup.state_store import load_json


@responses.activate
def test_cli_end_to_end_minimal(tmp_path: Path) -> None:
    """
    items.json作成→各記事の.md取得→画像DL→article.md保存→state更新→articles.md生成まで。
    """
    # API: list_user_items
    responses.get(
        "https://qiita.com/api/v2/users/nouernet/items",
        json=[
            {
                "id": "790e1b3b07ea9545e436",
                "title": "t",
                "url": "https://qiita.com/nouernet/items/790e1b3b07ea9545e436",
                "body": "",
                "created_at": "c",
                "updated_at": "u",
            }
        ],
        match=[responses.matchers.query_param_matcher({"page": "1", "per_page": "100"})],
        status=200,
    )
    responses.get(
        "https://qiita.com/api/v2/users/nouernet/items",
        json=[],
        match=[responses.matchers.query_param_matcher({"page": "2", "per_page": "100"})],
        status=200,
    )

    # Markdown (.md)
    responses.get(
        "https://qiita.com/nouernet/items/790e1b3b07ea9545e436.md",
        body="![a](https://example.com/a.png)\n",
        status=200,
    )

    # Image
    responses.get("https://example.com/a.png", body=b"\x89PNG\r\n", status=200)

    code = main(["nouernet", "--out", str(tmp_path)])
    assert code == 0

    user_root = tmp_path / "nouernet"
    items = load_json(user_root / "items.json")
    assert isinstance(items, list) and items[0]["id"] == "790e1b3b07ea9545e436"

    state = load_json(user_root / "state.json")
    assert state["items"]["790e1b3b07ea9545e436"]["exported"] is True

    # URLがローカル相対に書き換わっている
    article_dir = user_root / "790e1b3b07ea9545e436_t"
    md = (article_dir / "article.md").read_text(encoding="utf-8")
    assert "images/a.png" in md

    # インデックス生成
    index = (user_root / "articles.md").read_text(encoding="utf-8")
    assert "nouernet の記事一覧" in index


@responses.activate
def test_cli_resume_uses_existing_items_json(tmp_path: Path) -> None:
    # 先に items.json を作っておく（resume時はAPIを呼ばない想定）
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    (user_root / "items.json").write_text(
        '[{"id":"1","title":"t","url":"https://qiita.com/nouernet/items/1","created_at":"","updated_at":""}]\n',
        encoding="utf-8",
    )
    (user_root / "state.json").write_text('{"version":1,"user_id":"nouernet","items":{"1":{"exported":true,"title":"t","url":"u","markdown_file":"1/article.md"}}}\n', encoding="utf-8")
    (user_root / "articles.md").write_text("", encoding="utf-8")

    code = main(["nouernet", "--out", str(tmp_path), "--resume"])
    assert code == 0
    index = (user_root / "articles.md").read_text(encoding="utf-8")
    assert "t" in index


@responses.activate
def test_cli_resume_refresh_items_fetches_from_api(tmp_path: Path) -> None:
    # 既存items.jsonが1件でも、--refresh-itemsでAPI再取得される
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    (user_root / "items.json").write_text(
        '[{"id":"1","title":"old","url":"https://qiita.com/nouernet/items/1","created_at":"","updated_at":""}]\n',
        encoding="utf-8",
    )
    (user_root / "state.json").write_text('{"version":1,"user_id":"nouernet","items":{}}\n', encoding="utf-8")

    responses.get(
        "https://qiita.com/api/v2/users/nouernet/items",
        json=[
            {
                "id": "2",
                "title": "new",
                "url": "https://qiita.com/nouernet/items/2",
                "body": "",
                "created_at": "c",
                "updated_at": "u",
            }
        ],
        match=[responses.matchers.query_param_matcher({"page": "1", "per_page": "100"})],
        status=200,
    )
    responses.get(
        "https://qiita.com/api/v2/users/nouernet/items",
        json=[],
        match=[responses.matchers.query_param_matcher({"page": "2", "per_page": "100"})],
        status=200,
    )
    responses.get("https://qiita.com/nouernet/items/2.md", body="text\n", status=200)

    code = main(["nouernet", "--out", str(tmp_path), "--resume", "--refresh-items", "--overwrite"])
    assert code == 0
    items = load_json(user_root / "items.json")
    assert isinstance(items, list) and items[0]["id"] == "2"


@responses.activate
def test_cli_fatal_error_returns_2(tmp_path: Path) -> None:
    code = main(["nouernet", "--out", str(tmp_path), "--per-page", "0"])
    assert code == 2


@responses.activate
def test_cli_export_error_returns_1_and_records_state(tmp_path: Path) -> None:
    responses.get(
        "https://qiita.com/api/v2/users/nouernet/items",
        json=[
            {
                "id": "1",
                "title": "t",
                "url": "https://qiita.com/nouernet/items/1",
                "body": "",
                "created_at": "c",
                "updated_at": "u",
            }
        ],
        match=[responses.matchers.query_param_matcher({"page": "1", "per_page": "100"})],
        status=200,
    )
    responses.get(
        "https://qiita.com/api/v2/users/nouernet/items",
        json=[],
        match=[responses.matchers.query_param_matcher({"page": "2", "per_page": "100"})],
        status=200,
    )
    responses.get("https://qiita.com/nouernet/items/1.md", body="nope", status=404)

    code = main(["nouernet", "--out", str(tmp_path)])
    assert code == 1

    state = load_json(tmp_path / "nouernet" / "state.json")
    assert state["items"]["1"]["exported"] is False
    assert "last_error" in state["items"]["1"]


@responses.activate
def test_cli_single_item_by_id_success(tmp_path: Path) -> None:
    # get_item
    responses.get(
        "https://qiita.com/api/v2/items/790e1b3b07ea9545e436",
        json={
            "id": "790e1b3b07ea9545e436",
            "title": "t",
            "url": "https://qiita.com/nouernet/items/790e1b3b07ea9545e436",
            "body": "",
            "created_at": "c",
            "updated_at": "u",
        },
        status=200,
    )
    # Markdown (.md)
    responses.get(
        "https://qiita.com/nouernet/items/790e1b3b07ea9545e436.md",
        body="text\n",
        status=200,
    )

    code = main(
        [
            "nouernet",
            "--out",
            str(tmp_path),
            "--item-id",
            "790e1b3b07ea9545e436",
        ]
    )
    assert code == 0
    items = load_json(tmp_path / "nouernet" / "items.json")
    assert isinstance(items, list) and items[0]["id"] == "790e1b3b07ea9545e436"


@responses.activate
def test_cli_single_item_user_mismatch_returns_2(tmp_path: Path) -> None:
    responses.get(
        "https://qiita.com/api/v2/items/1",
        json={
            "id": "1",
            "title": "t",
            "url": "https://qiita.com/other/items/1",
            "body": "",
            "created_at": "c",
            "updated_at": "u",
        },
        status=200,
    )
    code = main(["nouernet", "--out", str(tmp_path), "--item-id", "1"])
    assert code == 2


@responses.activate
def test_cli_single_item_resume_uses_existing_items_json(tmp_path: Path) -> None:
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    (user_root / "items.json").write_text(
        '[{"id":"1","title":"t","url":"https://qiita.com/nouernet/items/1","created_at":"","updated_at":""}]\n',
        encoding="utf-8",
    )
    (user_root / "state.json").write_text(
        '{"version":1,"user_id":"nouernet","items":{}}\n',
        encoding="utf-8",
    )

    # resume時は items.json を使うので get_item は呼ばれない。Markdown取得だけモック。
    responses.get("https://qiita.com/nouernet/items/1.md", body="text\n", status=200)

    code = main(["nouernet", "--out", str(tmp_path), "--item-id", "1", "--resume", "--overwrite"])
    assert code == 0


@responses.activate
def test_cli_single_item_resume_invalid_items_json_returns_2(tmp_path: Path) -> None:
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    (user_root / "items.json").write_text('{"bad":true}\n', encoding="utf-8")
    (user_root / "state.json").write_text('{"version":1,"user_id":"nouernet","items":{}}\n', encoding="utf-8")

    code = main(["nouernet", "--out", str(tmp_path), "--item-id", "1", "--resume"])
    assert code == 2


@responses.activate
def test_cli_progress_for_multiple_items_skip_and_ok(tmp_path: Path) -> None:
    # total>1 で SKIP と START/OK を踏む
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    (user_root / "items.json").write_text(
        (
            '[{"id":"1","title":"t1","url":"https://qiita.com/nouernet/items/1","created_at":"","updated_at":""},'
            '{"id":"2","title":"t2","url":"https://qiita.com/nouernet/items/2","created_at":"","updated_at":""}]\n'
        ),
        encoding="utf-8",
    )
    (user_root / "state.json").write_text(
        '{"version":1,"user_id":"nouernet","items":{"1":{"exported":true,"title":"t1","url":"u1","markdown_file":"1/article.md"}}}\n',
        encoding="utf-8",
    )

    responses.get("https://qiita.com/nouernet/items/2.md", body="text\n", status=200)
    code = main(["nouernet", "--out", str(tmp_path), "--resume", "--overwrite"])
    assert code == 0


@responses.activate
def test_cli_progress_for_multiple_items_ng(tmp_path: Path) -> None:
    # total>1 で START/NG を踏む
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    (user_root / "items.json").write_text(
        (
            '[{"id":"1","title":"t1","url":"https://qiita.com/nouernet/items/1","created_at":"","updated_at":""},'
            '{"id":"2","title":"t2","url":"https://qiita.com/nouernet/items/2","created_at":"","updated_at":""}]\n'
        ),
        encoding="utf-8",
    )
    (user_root / "state.json").write_text('{"version":1,"user_id":"nouernet","items":{}}\n', encoding="utf-8")

    # 1件目が失敗する（2件目はexportしないように既にexportedにしてSKIPさせる）
    responses.get("https://qiita.com/nouernet/items/1.md", body="nope", status=404)
    # 2件目はスキップにするため、stateを実行前に更新しておく
    (user_root / "state.json").write_text(
        '{"version":1,"user_id":"nouernet","items":{"2":{"exported":true,"title":"t2","url":"u2","markdown_file":"2/article.md"}}}\n',
        encoding="utf-8",
    )

    code = main(["nouernet", "--out", str(tmp_path), "--resume", "--overwrite"])
    assert code == 1


def test_cli_verify_and_fix(tmp_path: Path) -> None:
    # verify: exported=false かつ markdownがある -> 要対応で exit 1
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    (user_root / "items.json").write_text(
        '[{"id":"1","title":"t","url":"u","created_at":"","updated_at":""}]\n',
        encoding="utf-8",
    )
    (user_root / "state.json").write_text(
        '{"version":1,"user_id":"nouernet","items":{"1":{"exported":false,"markdown_file":"1/article.md","title":"t","url":"u"}}}\n',
        encoding="utf-8",
    )
    (user_root / "1").mkdir(parents=True, exist_ok=True)
    (user_root / "1" / "article.md").write_text("x", encoding="utf-8")

    code_verify = main(["nouernet", "--out", str(tmp_path), "--resume", "--verify"])
    assert code_verify == 1

    # fix: stateを修正して完了（ネットワーク無し）。fix後verifyも走る。
    code_fix = main(["nouernet", "--out", str(tmp_path), "--resume", "--fix"])
    assert code_fix == 0

    code_verify2 = main(["nouernet", "--out", str(tmp_path), "--resume", "--verify"])
    assert code_verify2 == 0


def test_export_one_with_retry_retries_and_succeeds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # export_itemをモックして、1回失敗→2回目成功を再現する
    from qiita_backup import cli as mod

    calls = {"n": 0}

    def fake_export_item(*_args: object, **_kwargs: object) -> dict[str, object]:
        calls["n"] += 1
        if calls["n"] == 1:
            raise mod.ExportError("boom")
        return {"items": {}}  # type: ignore[return-value]

    monkeypatch.setattr(mod, "export_item", fake_export_item)
    monkeypatch.setattr(mod, "atomic_write_json", lambda *_a, **_k: None)

    state, ok = _export_one_with_retry(
        client=object(),  # type: ignore[arg-type]
        user_root=tmp_path,
        paths=StatePaths(user_root_dir=tmp_path),
        item={"id": "1", "title": "t1"},
        state={"items": {}},
        overwrite=False,
        item_timeout_seconds=180.0,
        item_retries=2,
        progress_prefix="[1/2]",
        show_progress=False,
    )
    assert ok is True
    assert calls["n"] == 2


def test_export_one_with_retry_retries_and_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from qiita_backup import cli as mod

    def fake_export_item(*_args: object, **_kwargs: object) -> dict[str, object]:
        raise mod.ExportError("boom")

    monkeypatch.setattr(mod, "export_item", fake_export_item)
    monkeypatch.setattr(mod, "atomic_write_json", lambda *_a, **_k: None)

    _state, ok = _export_one_with_retry(
        client=object(),  # type: ignore[arg-type]
        user_root=tmp_path,
        paths=StatePaths(user_root_dir=tmp_path),
        item={"id": "1", "title": "t1"},
        state={"items": {}},
        overwrite=False,
        item_timeout_seconds=180.0,
        item_retries=1,
        progress_prefix="[1/2]",
        show_progress=False,
    )
    assert ok is False


def test_export_one_with_retry_invalid_retries_raises(tmp_path: Path) -> None:
    try:
        _ = _export_one_with_retry(
            client=object(),  # type: ignore[arg-type]
            user_root=tmp_path,
            paths=StatePaths(user_root_dir=tmp_path),
            item={"id": "1"},
            state={"items": {}},
            overwrite=False,
            item_timeout_seconds=180.0,
            item_retries=-1,
            progress_prefix="[1/1]",
            show_progress=False,
        )
    except ValueError as exc:
        assert "item_retries" in str(exc)
    else:
        raise AssertionError("Expected ValueError")


@responses.activate
def test_cli_resume_invalid_items_json_returns_2(tmp_path: Path) -> None:
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    (user_root / "items.json").write_text('{"bad":true}\n', encoding="utf-8")
    code = main(["nouernet", "--out", str(tmp_path), "--resume"])
    assert code == 2


@responses.activate
def test_cli_resume_invalid_state_json_returns_2(tmp_path: Path) -> None:
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    (user_root / "items.json").write_text("[]\n", encoding="utf-8")
    (user_root / "state.json").write_text("[]\n", encoding="utf-8")
    code = main(["nouernet", "--out", str(tmp_path), "--resume"])
    assert code == 2


def test_export_item_existing_dir_marks_exported(tmp_path: Path) -> None:
    class StubClient:
        def download_markdown(self, _url: str) -> str:
            raise AssertionError("should not be called")

    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    article_dir = user_root / "1_t"
    article_dir.mkdir(parents=True, exist_ok=True)
    (article_dir / "article.md").write_text("x", encoding="utf-8")

    state: dict[str, object] = {"items": {}}
    out = export_item(
        StubClient(),  # type: ignore[arg-type]
        user_root,
        {"id": "1", "title": "t", "url": "u"},
        state,  # type: ignore[arg-type]
        overwrite=False,
    )
    assert out["items"]["1"]["exported"] is True  # type: ignore[index]


@responses.activate
def test_export_item_image_download_failure_records_status(tmp_path: Path) -> None:
    from qiita_backup.qiita_client import QiitaClient

    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    state: dict[str, object] = {"items": {}}

    client = QiitaClient()
    responses.get("https://qiita.com/nouernet/items/1.md", body="![a](https://example.com/a.png)\n", status=200)
    responses.get("https://example.com/a.png", body="nope", status=404)

    out = export_item(
        client,
        user_root,
        {"id": "1", "title": "t", "url": "https://qiita.com/nouernet/items/1"},
        state,  # type: ignore[arg-type]
        overwrite=True,
    )
    images = out["items"]["1"]["images"]  # type: ignore[index]
    assert images[0]["status"].startswith("failed:")  # type: ignore[index]


def test_exporter_helpers_decide_path_and_guess_ext(tmp_path: Path) -> None:
    images_dir = tmp_path / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    # .jpegは.jpgへ
    assert _guess_ext_from_url_or_default("https://example.com/a.jpeg") == ".jpg"
    # 拡張子無しは.bin
    assert _guess_ext_from_url_or_default("https://example.com/a") == ".bin"

    rel1, abs1 = _decide_image_path(images_dir, "https://example.com/a.png")
    assert rel1 == "images/a.png"
    abs1.write_bytes(b"x")

    # 衝突時は連番
    rel2, _abs2 = _decide_image_path(images_dir, "https://example.com/a.png")
    assert rel2 == "images/a_2.png"

    # ファイル名が無いURLでもハッシュで決まる
    rel3, _abs3 = _decide_image_path(images_dir, "https://example.com/")
    assert rel3.startswith("images/")


def test_export_item_timeout_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from qiita_backup.qiita_client import QiitaClient

    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    state: dict[str, object] = {"items": {}}

    client = QiitaClient()

    # 時間が進むようにmonotonicを偽装（2回目のチェックでタイムアウト）
    times = iter([0.0, 1.0, 999.0])
    monkeypatch.setattr("qiita_backup.exporter.time.monotonic", lambda: next(times))

    # Markdownは取得できるが、その直後にタイムアウトさせる
    def fake_download_markdown(_url: str) -> str:
        return "![a](https://example.com/a.png)\n"

    monkeypatch.setattr(client, "download_markdown", fake_download_markdown)

    try:
        _ = export_item(
            client,
            user_root,
            {"id": "1", "title": "t", "url": "https://qiita.com/nouernet/items/1"},
            state,  # type: ignore[arg-type]
            overwrite=True,
            max_item_seconds=2.0,
        )
    except Exception as exc:
        assert "timed out" in str(exc)
    else:
        raise AssertionError("Expected timeout")


def test_export_item_invalid_max_seconds_raises(tmp_path: Path) -> None:
    from qiita_backup.qiita_client import QiitaClient

    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    state: dict[str, object] = {"items": {}}

    client = QiitaClient()
    try:
        _ = export_item(
            client,
            user_root,
            {"id": "1", "title": "t", "url": "https://qiita.com/nouernet/items/1"},
            state,  # type: ignore[arg-type]
            overwrite=True,
            max_item_seconds=0.0,
        )
    except Exception as exc:
        assert "positive" in str(exc)
    else:
        raise AssertionError("Expected ValueError-like ExportError")


def test_export_item_bubbles_exporterror_from_download(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    画像DL中にExportErrorが発生した場合は、その記事を中断（リトライ対象）できるように例外を握りつぶさない。
    """
    from qiita_backup.qiita_client import QiitaClient
    import qiita_backup.exporter as mod

    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    state: dict[str, object] = {"items": {}}

    client = QiitaClient()
    monkeypatch.setattr(client, "download_markdown", lambda _u: "![a](https://example.com/a.png)\n")

    def boom(*_args: object, **_kwargs: object) -> None:
        raise mod.ExportError("boom")

    monkeypatch.setattr(mod, "_download_binary", boom)

    try:
        _ = export_item(
            client,
            user_root,
            {"id": "1", "title": "t", "url": "https://qiita.com/nouernet/items/1"},
            state,  # type: ignore[arg-type]
            overwrite=True,
            max_item_seconds=180.0,
        )
    except Exception as exc:
        assert "boom" in str(exc)
    else:
        raise AssertionError("Expected ExportError")

