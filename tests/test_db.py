"""Tests for db.py helpers (no network needed)."""

import db
from db import is_expired_event, make_event_id, normalize_event_date, try_acquire_run_lock


class TestNormalizeEventDate:
    def test_none_and_blank(self):
        assert normalize_event_date(None) is None
        assert normalize_event_date("   ") is None

    def test_iso_date(self):
        assert normalize_event_date("2026-06-20") == "2026-06-20"

    def test_chinese_date(self):
        assert normalize_event_date("2026年5月3日 19:30") == "2026-05-03"

    def test_dotted_date(self):
        assert normalize_event_date("2026.05.16") == "2026-05-16"

    def test_range_same_year(self):
        assert normalize_event_date("2026.05.16-05.17") == "2026-05-16 ~ 2026-05-17"

    def test_range_year_rollover(self):
        # End month earlier than start month and no explicit end year -> +1 year.
        assert normalize_event_date("2026-12-30 ~ 01-02") == "2026-12-30 ~ 2027-01-02"

    def test_unparseable_passthrough(self):
        assert normalize_event_date("待定") == "待定"


class TestEventExpiration:
    def test_single_date(self):
        assert is_expired_event("2026-06-09", today="2026-06-10") is True
        assert is_expired_event("2026-06-10", today="2026-06-10") is False
        assert is_expired_event("2026-06-11", today="2026-06-10") is False

    def test_range_uses_end_date(self):
        assert is_expired_event("2026-06-01 ~ 2026-06-12", today="2026-06-10") is False
        assert is_expired_event("2026-06-01 ~ 2026-06-09", today="2026-06-10") is True

    def test_unparseable_and_undated_are_kept(self):
        assert is_expired_event(None, today="2026-06-10") is False
        assert is_expired_event("待定", today="2026-06-10") is False

    def test_cross_year_range(self):
        assert is_expired_event("2026.12.30 ~ 01.02", today="2027-01-01") is False
        assert is_expired_event("2026.12.30 ~ 01.02", today="2027-01-03") is True


class TestMakeEventId:
    def test_stable_and_16_chars(self):
        event = {
            "type": "concert",
            "artist": "周杰伦",
            "event_date": "2026-06-20",
            "venue": "梅赛德斯",
        }
        first = make_event_id(event)
        assert len(first) == 16
        assert first == make_event_id(dict(event))

    def test_artist_preferred_over_title(self):
        with_artist = {"type": "concert", "artist": "A", "title": "T", "event_date": "d", "venue": "v"}
        title_only = {"type": "concert", "artist": "A", "event_date": "d", "venue": "v"}
        assert make_event_id(with_artist) == make_event_id(title_only)

    def test_different_venue_different_id(self):
        base = {"type": "concert", "artist": "A", "event_date": "d", "venue": "v1"}
        other = {**base, "venue": "v2"}
        assert make_event_id(base) != make_event_id(other)


class TestRunLock:
    def test_nested_lock_is_not_acquired(self, tmp_path, monkeypatch):
        monkeypatch.setattr(db, "DATA_DIR", tmp_path)

        with try_acquire_run_lock() as first:
            assert first is True
            with try_acquire_run_lock() as second:
                assert second is False

        assert (tmp_path / "run.lock").exists()

    def test_lock_releases_after_context(self, tmp_path, monkeypatch):
        monkeypatch.setattr(db, "DATA_DIR", tmp_path)

        with try_acquire_run_lock() as first:
            assert first is True

        with try_acquire_run_lock() as second:
            assert second is True
