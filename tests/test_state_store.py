from pathlib import Path

import pytest

from qiita_backup.errors import StateError
from qiita_backup.state_store import atomic_write_json, ensure_initial_state, load_json, mark_item_status


def test_ensure_initial_state() -> None:
    state = ensure_initial_state("nouernet")
    assert state["version"] == 1
    assert state["user_id"] == "nouernet"
    assert state["items"] == {}


def test_atomic_write_and_load_json_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    atomic_write_json(path, {"a": 1})
    assert load_json(path) == {"a": 1}


def test_load_json_invalid_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(StateError):
        _ = load_json(path)


def test_load_json_not_found_passthrough(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        _ = load_json(tmp_path / "missing.json")


def test_load_json_oserror_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "x.json"

    def boom(*_args: object, **_kwargs: object) -> str:
        raise OSError("nope")

    monkeypatch.setattr(Path, "read_text", boom)
    with pytest.raises(StateError):
        _ = load_json(path)


def test_atomic_write_json_oserror_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "x.json"

    def boom(*_args: object, **_kwargs: object) -> None:
        raise OSError("nope")

    monkeypatch.setattr(Path, "write_text", boom)
    with pytest.raises(StateError):
        atomic_write_json(path, {"a": 1})


def test_mark_item_status_updates_and_clears_last_error() -> None:
    state: dict[str, object] = {"items": {}}
    mark_item_status(
        state,  # type: ignore[arg-type]
        "id1",
        title="t",
        url="u",
        exported=False,
        last_error="err",
    )
    assert state["items"]["id1"]["last_error"] == "err"  # type: ignore[index]

    mark_item_status(
        state,  # type: ignore[arg-type]
        "id1",
        title="t",
        url="u",
        exported=True,
        last_error=None,
    )
    assert "last_error" not in state["items"]["id1"]  # type: ignore[index]

