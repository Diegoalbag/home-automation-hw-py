"""What the house did, stored: settings lookup and the events table (DATA-02).

Sync SQLAlchemy only, no FastAPI import. Functions here never commit: the caller's change
and its event share one transaction, so a refused change leaves no event behind.
"""
import json
from datetime import datetime, timezone

from sqlalchemy import select

from .models import Event, Setting

# Rows whose source is one of these are shown as simulated everywhere.
SIM_SOURCES = ("sim", "demo")


def get_setting(session, key, default=None):
    """The text value of a settings row, or `default` when the key is missing."""
    value = session.scalar(select(Setting.value).where(Setting.key == key))
    return default if value is None else value


def add_event(session, type, ts=None, room_id=None, sensor_id=None, user_id=None, payload=None, source="app"):
    """Insert one event (ts defaults to the UTC time now). Does not commit."""
    event = Event(
        ts=ts or datetime.now(timezone.utc),
        type=type,
        room_id=room_id,
        sensor_id=sensor_id,
        user_id=user_id,
        payload_json=None if payload is None else json.dumps(payload, sort_keys=True, ensure_ascii=False),
        source=source,
    )
    session.add(event)
    return event
