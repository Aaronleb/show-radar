import db
from app import api, database


def _setup(tmp_path, monkeypatch):
    path = tmp_path / "events.db"
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setattr(database, "DB_PATH", path)
    db.init_db()
    rows = [
        ("A", "2027-01-03", "2026-12-10 10:00"),
        ("B", "2027-01-01", "2026-12-12T10:00"),
        ("C", "2027-01-02", None),
        ("D", "2027-01-04", "待定"),
        ("E", None, "2026-12-01 09:00"),
    ]
    for title, event_date, on_sale_time in rows:
        db.upsert_event(
            {
                "type": "concert",
                "title": title,
                "venue": title,
                "event_date": event_date,
                "on_sale_time": on_sale_time,
                "source": "damai",
            }
        )


def _titles(items):
    return [item["title"] for item in items]


def test_default_event_date_sort_keeps_unknown_last(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)

    items = database.list_events()

    assert _titles(items) == ["B", "C", "A", "D", "E"]


def test_event_date_descending_keeps_unknown_last(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)

    items = database.list_events(sort="event_date", order="desc")

    assert _titles(items) == ["D", "A", "C", "B", "E"]


def test_on_sale_sort_normalizes_datetime_separator_and_puts_tbd_last(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)

    ascending = database.list_events(sort="on_sale_time")
    descending = database.list_events(sort="on_sale_time", order="desc")

    assert _titles(ascending) == ["E", "A", "B", "C", "D"]
    assert _titles(descending) == ["B", "A", "E", "C", "D"]


def test_sorted_pagination_is_stable(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)

    first = database.list_events(sort="event_date", limit=2)
    second = database.list_events(sort="event_date", limit=2, offset=2)

    assert _titles(first) == ["B", "C"]
    assert _titles(second) == ["A", "D"]
    assert not set(_titles(first)) & set(_titles(second))


def test_events_api_exposes_sort_without_changing_count(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)

    response = api.get_events(sort="on_sale_time", order="desc", limit=100, offset=0, _=None)

    assert response["sort"] == "on_sale_time"
    assert response["order"] == "desc"
    assert response["total"] == 5
    assert _titles(response["items"]) == ["B", "A", "E", "C", "D"]
