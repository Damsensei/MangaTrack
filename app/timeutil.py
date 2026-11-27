from datetime import datetime
from zoneinfo import ZoneInfo

from . import config


def now():
    return datetime.now(ZoneInfo(config.TZ))


def now_iso():
    return now().isoformat(timespec="seconds")


def today():
    return now().date().isoformat()
