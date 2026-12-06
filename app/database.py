"""Read-only database helpers for the Phase 1 API.

The existing root-level ``db.py`` remains the write path for the local worker.
This module gives the API a small query surface without changing the current
daily pipeline.
"""

from contextlib import contextmanager
from datetime import datetime
from typing import Any
import sqlite3

from app.paths import DB_PATH, DIGEST_DIR, ROOT
from db import apply_pragmas

UNEXPIRED_EVENT_SQL = """
(
    event_date IS NULL
    OR event_date NOT GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
    OR (instr(event_date, ' ~ ') = 0 AND event_date >= ?)
    OR (
        instr(event_date, ' ~ ') > 0
        AND substr(event_date, instr(event_date, ' ~ ') + 3, 10) >= ?
    )
)
"""


@contextmanager
def _conn():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    apply_pragmas(c)
    try:
        yield c
    finally:
        c.close()


def database_exists() -> bool:
    return DB_PATH.exists()


def list_events(
    *,
    city: str | None = None,
    event_type: str | None = None,
    source: str | None = None,
    interest_decision: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    sort: str = "event_date",
    order: str = "asc",
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Return events with lightweight filters for the first API milestone."""
    # DB schema is created once at app startup (see app.api lifespan), so the
    # read path no longer triggers a DDL write-lock on every request.
    if not database_exists():
        return []

    where: list[str] = []
    params: list[Any] = []

    if city:
        where.append("city = ?")
        params.append(city)
    if event_type:
        where.append("type = ?")
        params.append(event_type)
    if source:
        where.append("source = ?")
        params.append(source)
    if interest_decision:
        where.append("scores.decision = ?")
        params.append(interest_decision)
    if date_from:
        # 单日按当天、区间按结束日；空日期和“待定”等不可解析日期保留。
        where.append(UNEXPIRED_EVENT_SQL)
        params.extend([date_from, date_from])
    if date_to:
        where.append("event_date <= ?")
        params.append(date_to)

    clause = f"WHERE {' AND '.join(where)}" if where else ""
    if sort not in {"event_date", "on_sale_time"}:
        raise ValueError(f"Unsupported event sort: {sort}")
    if order not in {"asc", "desc"}:
        raise ValueError(f"Unsupported event order: {order}")
    direction = order.upper()
    valid_event_date = "events.event_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'"
    if sort == "event_date":
        order_by = (
            f"CASE WHEN {valid_event_date} THEN 0 ELSE 1 END ASC, "
            f"events.event_date {direction}, events.first_seen DESC"
        )
    else:
        valid_on_sale = (
            "events.on_sale_time IS NOT NULL AND "
            "events.on_sale_time GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'"
        )
        order_by = (
            f"CASE WHEN {valid_on_sale} THEN 0 ELSE 1 END ASC, "
            f"CASE WHEN {valid_on_sale} THEN replace(events.on_sale_time, 'T', ' ') ELSE NULL END {direction}, "
            "events.event_date ASC, events.first_seen DESC"
        )
    params.extend([limit, offset])

    with _conn() as c:
        rows = c.execute(
            f"""
            SELECT
                events.*,
                scores.decision AS interest_decision,
                scores.match_score AS interest_match_score,
                scores.interest_category AS interest_category,
                scores.reason AS interest_reason,
                scores.uncertainty AS interest_uncertainty,
                scores.scored_at AS interest_scored_at
            FROM events
            LEFT JOIN event_interest_scores AS scores
                ON scores.event_id = events.id
            {clause}
            ORDER BY {order_by}
            LIMIT ? OFFSET ?
            """,
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def count_events(
    *,
    city: str | None = None,
    event_type: str | None = None,
    source: str | None = None,
    interest_decision: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> int:
    if not database_exists():
        return 0

    where: list[str] = []
    params: list[Any] = []
    if city:
        where.append("city = ?")
        params.append(city)
    if event_type:
        where.append("type = ?")
        params.append(event_type)
    if source:
        where.append("source = ?")
        params.append(source)
    if interest_decision:
        where.append("scores.decision = ?")
        params.append(interest_decision)
    if date_from:
        where.append(UNEXPIRED_EVENT_SQL)
        params.extend([date_from, date_from])
    if date_to:
        where.append("event_date <= ?")
        params.append(date_to)

    clause = f"WHERE {' AND '.join(where)}" if where else ""
    with _conn() as c:
        row = c.execute(
            f"""
            SELECT COUNT(*) AS count
            FROM events
            LEFT JOIN event_interest_scores AS scores
                ON scores.event_id = events.id
            {clause}
            """,
            params,
        ).fetchone()
    return int(row["count"] if row else 0)


def get_events_by_ids(ids: list[str]) -> list[dict[str, Any]]:
    """Fetch events (with interest fields) by id, preserving the given order.

    Missing ids are silently dropped. Used by the daily summary snapshot, which
    persists an ordered list of event ids.
    """
    if not ids or not database_exists():
        return []
    placeholders = ",".join("?" for _ in ids)
    with _conn() as c:
        rows = c.execute(
            f"""
            SELECT
                events.*,
                scores.decision AS interest_decision,
                scores.match_score AS interest_match_score,
                scores.interest_category AS interest_category,
                scores.reason AS interest_reason,
                scores.uncertainty AS interest_uncertainty,
                scores.scored_at AS interest_scored_at
            FROM events
            LEFT JOIN event_interest_scores AS scores
                ON scores.event_id = events.id
            WHERE events.id IN ({placeholders})
            """,
            ids,
        ).fetchall()
    by_id = {row["id"]: dict(row) for row in rows}
    return [by_id[i] for i in ids if i in by_id]


def read_digest(day: str | None = None) -> dict[str, Any] | None:
    """Read a generated Markdown digest from disk."""
    digest_date = day or datetime.now().strftime("%Y-%m-%d")
    path = DIGEST_DIR / f"digest_{digest_date}.md"
    if not path.exists():
        return None

    return _read_digest_file(path, digest_date)


def list_digests(limit: int = 14, before_or_on: str | None = None) -> list[dict[str, Any]]:
    """List generated Markdown digests, newest first."""
    latest_date = before_or_on or datetime.now().strftime("%Y-%m-%d")
    if limit <= 0 or not DIGEST_DIR.exists():
        return []

    digests: list[dict[str, Any]] = []
    for path in sorted(DIGEST_DIR.glob("digest_*.md"), reverse=True):
        digest_date = path.stem.removeprefix("digest_")
        if digest_date > latest_date:
            continue
        digest = _read_digest_file(path, digest_date)
        digests.append(digest)
        if len(digests) >= limit:
            break
    return digests


def _read_digest_file(path, digest_date: str) -> dict[str, Any]:
    markdown = path.read_text(encoding="utf-8")
    try:
        display_path = str(path.relative_to(ROOT))
    except ValueError:
        display_path = str(path)
    return {
        "date": digest_date,
        "markdown": markdown,
        "path": display_path,
        "event_count": _extract_event_count(markdown),
    }


def _extract_event_count(markdown: str) -> int | None:
    for line in markdown.splitlines():
        if line.startswith("共 **") and "** 条" in line:
            count_text = line.removeprefix("共 **").split("** 条", 1)[0]
            try:
                return int(count_text)
            except ValueError:
                return None
    return None
