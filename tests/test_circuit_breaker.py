"""circuit_breaker の状態遷移テスト (open / 自動復帰 / 手動リセット / 壊れた状態ファイル)。

STATE_FILE はモジュール import 時に確定するため、テストごとに tmp_path へ差し替える。
実際の data/cache には触れない。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src import circuit_breaker as cb


@pytest.fixture
def state_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "circuit_breakers.json"
    monkeypatch.setattr(cb, "STATE_FILE", path)
    monkeypatch.delenv("BREAKER_RESET", raising=False)
    return path


def _fake_now(monkeypatch: pytest.MonkeyPatch, when: datetime) -> None:
    monkeypatch.setattr(cb, "utc_now", lambda: when)


def test_closed_when_no_state_file(state_file: Path):
    assert not state_file.exists()
    assert cb.is_open("x_twscrape") is False


def test_trip_opens_and_persists_reason(state_file: Path):
    cb.trip("x_twscrape", "login failed")

    assert cb.is_open("x_twscrape") is True
    saved = json.loads(state_file.read_text(encoding="utf-8"))
    assert saved["x_twscrape"]["state"] == "open"
    assert saved["x_twscrape"]["reason"] == "login failed"
    assert saved["x_twscrape"]["auto_reset_at"] is None


def test_breakers_are_independent(state_file: Path):
    cb.trip("a", "boom")

    assert cb.is_open("a") is True
    assert cb.is_open("b") is False


def test_clear_closes_breaker(state_file: Path):
    cb.trip("a", "boom")
    cb.clear("a")

    assert cb.is_open("a") is False
    assert "a" not in json.loads(state_file.read_text(encoding="utf-8"))


def test_clear_unknown_name_is_noop(state_file: Path):
    cb.clear("never-tripped")

    assert cb.is_open("never-tripped") is False


def test_auto_reset_closes_after_deadline(state_file: Path, monkeypatch: pytest.MonkeyPatch):
    start = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)
    _fake_now(monkeypatch, start)
    cb.trip("rss", "429", auto_reset_hours=2)

    _fake_now(monkeypatch, start + timedelta(hours=1))
    assert cb.is_open("rss") is True

    _fake_now(monkeypatch, start + timedelta(hours=2))
    assert cb.is_open("rss") is False
    # 自動復帰時に状態からも消えている
    assert "rss" not in json.loads(state_file.read_text(encoding="utf-8"))


def test_without_auto_reset_stays_open(state_file: Path, monkeypatch: pytest.MonkeyPatch):
    start = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)
    _fake_now(monkeypatch, start)
    cb.trip("rss", "down")

    _fake_now(monkeypatch, start + timedelta(days=30))
    assert cb.is_open("rss") is True


def test_naive_legacy_timestamp_is_treated_as_utc(state_file: Path, monkeypatch: pytest.MonkeyPatch):
    """tz 無しの古い auto_reset_at (utcnow().isoformat() 由来) も UTC として比較する。"""
    state_file.write_text(
        json.dumps(
            {
                "rss": {
                    "state": "open",
                    "tripped_at": "2026-12-26T00:00:00",
                    "reason": "old",
                    "auto_reset_at": "2026-12-26T01:00:00",
                }
            }
        ),
        encoding="utf-8",
    )
    _fake_now(monkeypatch, datetime(2026, 12, 26, 2, 0, tzinfo=timezone.utc))

    assert cb.is_open("rss") is False


def test_manual_reset_via_env(state_file: Path, monkeypatch: pytest.MonkeyPatch):
    cb.trip("x_twscrape", "boom")
    monkeypatch.setenv("BREAKER_RESET", "other, x_twscrape")

    assert cb.is_open("x_twscrape") is False
    assert "x_twscrape" not in json.loads(state_file.read_text(encoding="utf-8"))


def test_corrupt_state_file_falls_back_to_closed(state_file: Path):
    state_file.write_text("{not json", encoding="utf-8")

    assert cb.is_open("anything") is False

    # 壊れていても trip は新しい状態で上書きできる
    cb.trip("anything", "recovered")
    assert cb.is_open("anything") is True
