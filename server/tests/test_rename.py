"""Timekeeper became Bookings in 0.17.0: old folders move on start, and old variables still work
for one more release."""

from __future__ import annotations

from pathlib import Path

import pytest

from studioapps.bookings.config import Settings


def test_old_account_folders_move(tmp_path: Path) -> None:
    old = tmp_path / "main" / "timekeeper"
    old.mkdir(parents=True)
    (old / "timekeeper.db").write_text("db")
    (old / "timekeeper.db-wal").write_text("wal")
    (old / "backups").mkdir()
    (tmp_path / "secret.key").write_text("key")
    settings = Settings(data_dir=tmp_path)
    assert settings.move_old_folders() == ["main"]
    assert not old.exists()
    assert settings.database_path("main").read_text() == "db"
    assert (settings.account_dir("main") / "bookings.db-wal").read_text() == "wal"
    assert (settings.account_dir("main") / "backups").is_dir()
    assert settings.secret_path.read_text() == "key"  # self-hosted: not in an app folder
    assert settings.move_old_folders() == []  # once only


def test_a_new_folder_is_never_overwritten(tmp_path: Path) -> None:
    (tmp_path / "main" / "timekeeper").mkdir(parents=True)
    (tmp_path / "main" / "bookings").mkdir()
    (tmp_path / "main" / "bookings" / "bookings.db").write_text("new")
    assert Settings(data_dir=tmp_path).move_old_folders() == []
    assert (tmp_path / "main" / "bookings" / "bookings.db").read_text() == "new"
    assert (tmp_path / "main" / "timekeeper").exists()


def test_behind_the_hub_nothing_is_touched(tmp_path: Path) -> None:
    """Behind StudioHub, Timekeeper's folders belong to its own server user: Bookings leaves them
    alone (0.20.0 crashed here, so the hub never saw it healthy)."""
    (tmp_path / "_apps" / "timekeeper").mkdir(parents=True)
    (tmp_path / "acme" / "timekeeper").mkdir(parents=True)
    (tmp_path / "acme" / "timekeeper" / "timekeeper.db").write_text("db")
    assert Settings(data_dir=tmp_path, hub=True).move_old_folders() == []
    assert (tmp_path / "acme" / "timekeeper" / "timekeeper.db").exists()


def test_a_folder_it_cant_move_doesnt_stop_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "main" / "timekeeper").mkdir(parents=True)

    def refuse(*_: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("studioapps.bookings.config.shutil.move", refuse)
    assert Settings(data_dir=tmp_path).move_old_folders() == []
    assert (tmp_path / "main" / "timekeeper").exists()


def test_old_variables_still_work(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("TIMEKEEPER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TIMEKEEPER_BASE_URL", "https://book.example.com")
    monkeypatch.setenv("BOOKINGS_ACCOUNT", "studio")
    monkeypatch.setenv("TIMEKEEPER_ACCOUNT", "ignored")
    settings = Settings.from_env()
    assert settings.data_dir == tmp_path and settings.base_url == "https://book.example.com"
    assert settings.account == "studio"  # the new name wins


def test_the_team_page_named_like_the_app(tmp_path: Path) -> None:
    """Behind the hub the app is at /bookings and its own week view is /bookings too:
    /bookings/bookings must open the page, not bounce to the start."""
    from fastapi.testclient import TestClient

    from studioapps.bookings.app import create_app

    app = create_app(Settings(data_dir=tmp_path, hosted=True, base_path="/bookings", worker=False))
    with TestClient(app, base_url="https://acme.getstudioapps.com", follow_redirects=False) as client:
        assert client.get("/bookings/bookings").status_code != 307
        assert client.get("/bookings/bookings/new").status_code != 307
        docs = client.get("/bookings/api/docs")
        assert docs.status_code == 200 and "/bookings/api/v1/openapi.json" in docs.text
