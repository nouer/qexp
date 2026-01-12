from qiita_backup.report import build_export_report, format_export_report


def test_report_formats_ok_and_ng() -> None:
    items = [
        {"id": "1", "title": "t1", "url": "u1"},
        {"id": "2", "title": "t2", "url": "u2"},
    ]
    state = {
        "items": {
            "1": {
                "exported": True,
                "markdown_file": "1/article.md",
                "images": [{"status": "downloaded"}, {"status": "failed: 404"}],
            },
            "2": {"exported": False, "last_error": "boom"},
        }
    }
    rows = build_export_report(items=items, state=state)
    out = format_export_report(rows, items_source="APIから取得", hint="h")
    assert "### エクスポート結果" in out
    assert "一覧ソース: APIから取得" in out
    assert "成功: 1 件" in out
    assert "失敗: 1 件" in out
    assert "ヒント: h" in out
    assert "[OK] t1 (1)" in out
    assert "ローカルMarkdown: 1/article.md" in out
    assert "画像: 1/2（失敗 1）" in out
    assert "[NG] t2 (2)" in out
    assert "エラー: boom" in out


def test_report_defensive_branches_for_bad_types() -> None:
    # stateがdictでない / itemsがdictでない / imagesがlistでない / item_stateがdictでない を通す
    items = [{"id": "1", "title": "", "url": "u"}]
    state = {"items": {"1": "not-dict"}}  # item_state not dict
    rows = build_export_report(items=items, state=state)
    assert rows[0].title == "1"

    state2 = {"items": {"1": {"exported": True, "images": "nope"}}}  # images not list
    rows2 = build_export_report(items=items, state=state2)
    assert rows2[0].images_total == 0

    state3 = {"items": "nope"}  # state_items not dict
    rows3 = build_export_report(items=items, state=state3)
    assert rows3[0].exported is False

    rows4 = build_export_report(items=items, state="nope")  # type: ignore[arg-type]
    assert rows4[0].exported is False

    # imagesにdict以外が混ざっている場合はスキップされる
    state5 = {"items": {"1": {"exported": True, "images": ["bad", {"status": "downloaded"}]}}}
    rows5 = build_export_report(items=items, state=state5)
    assert rows5[0].images_total == 2
    assert rows5[0].images_ok == 1

