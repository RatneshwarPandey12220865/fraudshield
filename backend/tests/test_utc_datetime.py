"""Timestamps must come back timezone-aware (UTC) even on SQLite, which drops the zone.

Without this, the API serialises naive datetimes (no offset) and browsers render them as local time —
5h30 off in India.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import Column, Integer, MetaData, Table, create_engine, insert, select

from app.core.database import UTCDateTime


def test_utc_datetime_round_trip_on_sqlite():
    engine = create_engine("sqlite://")
    meta = MetaData()
    t = Table("t", meta, Column("id", Integer, primary_key=True), Column("at", UTCDateTime()))
    meta.create_all(engine)
    ist = timezone(timedelta(hours=5, minutes=30))
    with engine.begin() as conn:
        conn.execute(insert(t), [
            {"id": 1, "at": datetime(2026, 1, 1, 17, 30, tzinfo=ist)},   # aware, non-UTC
            {"id": 2, "at": datetime(2026, 1, 1, 12, 0)},                # naive => treated as UTC
            {"id": 3, "at": None},
        ])
        rows = dict(conn.execute(select(t.c.id, t.c.at)).all())
    expected = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert rows[1] == expected and rows[1].utcoffset() == timedelta(0)
    assert rows[2] == expected and rows[2].tzinfo is not None
    assert rows[3] is None
    assert rows[1].isoformat().endswith("+00:00")
