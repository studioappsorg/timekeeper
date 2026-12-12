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


def test_behind_the_hub_the_secret_key_moves_too(tmp_path: Path) -> None:
    (tmp_path / "_apps" / "timekeeper").mkdir(parents=True)
    (tmp_path / "_apps" / "timekeeper" / "secret.key").write_text("key")
    (tmp_path / "acme" / "timekeeper").mkdir(parents=True)
    (tmp_path / "acme" / "timekeeper" / "timekeeper.db").write_text("db")
    settings = Settings(data_dir=tmp_path, hub=True)
    assert settings.move_old_folders() == ["acme"]
    assert settings.secret_path.read_text() == "key"
    assert settings.database_path("acme").read_text() == "db"
    assert not (tmp_path / "_apps" / "bookings" / "timekeeper").exists()


def test_old_variables_still_work(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("TIMEKEEPER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TIMEKEEPER_BASE_URL", "https://book.example.com")
    monkeypatch.setenv("BOOKINGS_ACCOUNT", "studio")
    monkeypatch.setenv("TIMEKEEPER_ACCOUNT", "ignored")
    settings = Settings.from_env()
    assert settings.data_dir == tmp_path and settings.base_url == "https://book.example.com"
    assert settings.account == "studio"  # the new name wins
