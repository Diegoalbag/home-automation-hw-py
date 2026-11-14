"""SQLAlchemy 2.1 models for the nine tables (DATA-03, D-08).

Generic on purpose: rooms, sensors (driver + params_json) and rules (role + position)
carry the configuration, so no column or name is specific to one sensor. Target:
PostgreSQL 18 (DEC-05). Defaults are server-side and valid on PostgreSQL.
"""
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    func,
    false,
    text,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin','user')", name="ck_users_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(Text, unique=True)
    email: Mapped[str | None] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text, server_default=text("'user'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    token_hash: Mapped[str] = mapped_column(Text)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    online: Mapped[bool] = mapped_column(server_default=false())
    applied_version: Mapped[int] = mapped_column(server_default=text("0"))


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (CheckConstraint("mode IN ('auto','manual')", name="ck_rooms_mode"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id"))
    light_pin: Mapped[int | None]  # null until esptool chip-id assigns pins (D-07)
    light_active_high: Mapped[bool] = mapped_column(server_default=true())
    mode: Mapped[str] = mapped_column(Text, server_default=text("'auto'"))
    manual_on: Mapped[bool] = mapped_column(server_default=false())
    default_on: Mapped[bool] = mapped_column(server_default=false())
    hold_s: Mapped[float] = mapped_column(server_default=text("25"))
    min_on_s: Mapped[float] = mapped_column(server_default=text("3"))
    min_off_s: Mapped[float] = mapped_column(server_default=text("1"))
    light_on: Mapped[bool | None]  # last REPORTED state (cache)
    light_reason: Mapped[str | None] = mapped_column(Text)
    light_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Sensor(Base):
    __tablename__ = "sensors"

    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"))
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id"))
    name: Mapped[str] = mapped_column(Text)
    driver: Mapped[str] = mapped_column(Text)
    pin: Mapped[int | None]
    params_json: Mapped[str] = mapped_column(Text, server_default=text("'{}'"))
    unit: Mapped[str | None] = mapped_column(Text)
    poll_ms: Mapped[int] = mapped_column(server_default=text("200"))
    deadband: Mapped[float] = mapped_column(server_default=text("0"))
    enabled: Mapped[bool] = mapped_column(server_default=true())
    valid_min: Mapped[float | None]
    valid_max: Mapped[float | None]
    last_value: Mapped[float | None]
    last_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Rule(Base):
    __tablename__ = "rules"
    __table_args__ = (
        CheckConstraint("op IN ('<','<=','>','>=','==')", name="ck_rules_op"),
        CheckConstraint("role IN ('require','trigger')", name="ck_rules_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"))
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensors.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(Text)
    op: Mapped[str] = mapped_column(Text)
    threshold: Mapped[float]
    hysteresis: Mapped[float] = mapped_column(server_default=text("0"))
    position: Mapped[int] = mapped_column(server_default=text("0"))
    enabled: Mapped[bool] = mapped_column(server_default=true())


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class Reading(Base):
    __tablename__ = "readings"
    __table_args__ = (Index("idx_readings_sensor_ts", "sensor_id", "ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensors.id", ondelete="CASCADE"))
    value: Mapped[float]
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (Index("idx_events_ts", "ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    type: Mapped[str] = mapped_column(Text)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"))
    sensor_id: Mapped[int | None] = mapped_column(ForeignKey("sensors.id"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    payload_json: Mapped[str | None] = mapped_column(Text)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint("severity IN ('info','warning','critical')", name="ck_alerts_severity"),
        CheckConstraint("status IN ('open','acknowledged','resolved')", name="ck_alerts_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    type: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text, server_default=text("'warning'"))
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"))
    sensor_id: Mapped[int | None] = mapped_column(ForeignKey("sensors.id"))
    message: Mapped[str] = mapped_column(Text)
    value: Mapped[float | None]
    status: Mapped[str] = mapped_column(Text, server_default=text("'open'"))
    acknowledged_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# One open (or acknowledged) alert per type and source: dedupe at the DB level.
Index(
    "uq_alert_open",
    Alert.type,
    func.coalesce(Alert.sensor_id, 0),
    func.coalesce(Alert.room_id, 0),
    unique=True,
    postgresql_where=text("status IN ('open','acknowledged')"),
)
