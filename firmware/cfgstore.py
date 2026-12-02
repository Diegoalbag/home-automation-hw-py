# portable: runs on MicroPython 1.29 and CPython 3.14. No f-strings, no annotations.
# What the board accepts from the server and how it keeps it in flash. Only behaviour
# keys are taken from a received document; pins, drivers and the sensor list stay as
# deployed (T-02-20). The file is written through a .tmp and a rename (T-02-21).
import os

try:
    import json
except ImportError:
    import ujson as json

SOFT_ROOM_KEYS = ("mode", "manual_on", "default_on", "auto")
SYNC_MIN_MS = 500
SYNC_MAX_MS = 60000
OPS = ("<", "<=", ">", ">=", "==")


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _valid_conds(items):
    if not isinstance(items, list):
        return False
    for c in items:
        if not isinstance(c, dict):
            return False
        if not _is_int(c.get("sensor_id")) or c.get("op") not in OPS or not _is_num(c.get("threshold")):
            return False
    return True


def valid(doc):
    """True when `doc` has the shape the firmware can apply."""
    if not isinstance(doc, dict):
        return False
    if not _is_int(doc.get("version")) or doc["version"] < 0:
        return False
    rooms = doc.get("rooms")
    if not isinstance(rooms, list):
        return False
    for r in rooms:
        if not isinstance(r, dict) or not _is_int(r.get("id")):
            return False
        if r.get("mode") not in ("auto", "manual"):
            return False
        if "auto" in r:
            a = r["auto"]
            if not isinstance(a, dict):
                return False
            if not _valid_conds(a.get("require", [])) or not _valid_conds(a.get("trigger", [])):
                return False
    return True


def merge(cur, new):
    """Copy the behaviour keys of `new` into `cur` in place. False (nothing changed) when invalid."""
    if not valid(new):
        return False
    by_id = {}
    for r in new["rooms"]:
        by_id[r["id"]] = r
    for room in cur["rooms"]:
        src = by_id.get(room["id"])
        if src is None:
            continue
        for k in SOFT_ROOM_KEYS:
            if k in src:
                room[k] = src[k]
        if "auto" not in src and "auto" in room:
            del room["auto"]  # no rules left: the room follows default_on
    cur["version"] = new["version"]
    s = new.get("sync_ms")
    if _is_num(s):
        s = int(s)
        if s < SYNC_MIN_MS:
            s = SYNC_MIN_MS
        if s > SYNC_MAX_MS:
            s = SYNC_MAX_MS
        cur["sync_ms"] = s
    return True


def save(doc, path):
    """Write path.tmp, close it, then rename it over `path`."""
    tmp = path + ".tmp"
    f = open(tmp, "w")
    try:
        json.dump(doc, f)
    finally:
        f.close()
    try:
        os.rename(tmp, path)
    except OSError:
        # FAT refuses to rename over an existing file: drop the old one and retry.
        os.remove(path)
        os.rename(tmp, path)


def _read(path):
    try:
        f = open(path)
    except OSError:
        return None
    try:
        doc = json.load(f)
    except (ValueError, OSError):
        doc = None
    finally:
        f.close()
    if isinstance(doc, dict) and isinstance(doc.get("rooms"), list) and isinstance(doc.get("sensors"), list):
        return doc
    return None


def load(path):
    """The saved document, falling back to path.tmp; None when neither is readable."""
    doc = _read(path)
    if doc is None:
        doc = _read(path + ".tmp")
    return doc
