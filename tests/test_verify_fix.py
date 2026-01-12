from pathlib import Path

from qiita_backup.verify_fix import fix_state_for_existing_markdown, format_verify_report, verify_items


def test_verify_items_and_fix_state_for_existing_markdown(tmp_path: Path) -> None:
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)

    items = [{"id": "1", "title": "t", "url": "u"}]
    state = {"items": {"1": {"exported": False, "markdown_file": "1/article.md", "title": "t", "url": "u"}}}

    # Markdownは存在するが exported=false
    (user_root / "1").mkdir(parents=True, exist_ok=True)
    (user_root / "1" / "article.md").write_text("x", encoding="utf-8")

    rows_before = verify_items(user_root=user_root, items=items, state=state)
    assert rows_before[0].needs_fix is True
    assert "stateがexported=false" in rows_before[0].fix_reason

    fixed = fix_state_for_existing_markdown(user_root=user_root, items=items, state=state)
    rows_after = verify_items(user_root=user_root, items=items, state=fixed)
    assert rows_after[0].exported is True
    assert rows_after[0].needs_fix is False

    report = format_verify_report(rows_after)
    assert "verify結果" in report


def test_verify_items_defensive_and_error_reasons(tmp_path: Path) -> None:
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)

    items = [
        {"id": "1", "title": "", "url": "u1"},  # title空
        {"id": "2", "title": "t2", "url": "u2"},
        {"id": "3", "title": "t3", "url": "u3"},
    ]
    # state_itemsがdictでない / item_stateがdictでない / last_errorあり / exported=trueだがファイル無し
    state: dict[str, object] = {
        "items": {
            "1": "nope",
            "2": {"exported": False, "last_error": "boom"},
            "3": {"exported": True, "markdown_file": "3/article.md"},
        }
    }

    rows = verify_items(user_root=user_root, items=items, state=state)  # type: ignore[arg-type]
    assert rows[0].title == "1"
    assert rows[1].needs_fix is True and "last_error" in rows[1].fix_reason
    assert rows[2].needs_fix is True and "Markdownが見つからない" in rows[2].fix_reason


def test_fix_state_creates_items_dict_if_broken(tmp_path: Path) -> None:
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    items = [{"id": "1", "title": "t", "url": "u"}]
    state: dict[str, object] = {"items": "nope"}

    # 期待パスにMarkdownを置く（markdown_file無しでもslugから導出できる）
    (user_root / "1_t").mkdir(parents=True, exist_ok=True)
    (user_root / "1_t" / "article.md").write_text("x", encoding="utf-8")

    fixed = fix_state_for_existing_markdown(user_root=user_root, items=items, state=state)  # type: ignore[arg-type]
    assert fixed["items"]["1"]["exported"] is True  # type: ignore[index]


def test_verify_items_state_items_not_dict(tmp_path: Path) -> None:
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    rows = verify_items(
        user_root=user_root,
        items=[{"id": "1", "title": "t", "url": "u"}],
        state={"items": "nope"},  # type: ignore[arg-type]
    )
    assert rows[0].needs_fix is True


def test_fix_state_item_state_not_dict(tmp_path: Path) -> None:
    user_root = tmp_path / "nouernet"
    user_root.mkdir(parents=True, exist_ok=True)
    items = [{"id": "1", "title": "t", "url": "u"}]
    state = {"items": {"1": "nope"}}
    (user_root / "1_t").mkdir(parents=True, exist_ok=True)
    (user_root / "1_t" / "article.md").write_text("x", encoding="utf-8")
    fixed = fix_state_for_existing_markdown(user_root=user_root, items=items, state=state)  # type: ignore[arg-type]
    assert fixed["items"]["1"]["exported"] is True  # type: ignore[index]

