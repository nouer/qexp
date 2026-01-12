from pathlib import Path

from qiita_backup.index_writer import write_articles_index


def test_write_articles_index_not_exported_branch(tmp_path: Path) -> None:
    path = tmp_path / "articles.md"
    items = [{"id": "1", "title": "t", "url": "u"}]
    state = {"items": {"1": {"exported": False}}}
    write_articles_index(path, user_id="nouernet", items=items, state=state)
    out = path.read_text(encoding="utf-8")
    assert "未エクスポート" in out

