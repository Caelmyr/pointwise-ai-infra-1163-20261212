from contextlib import contextmanager
import json
import re
import sqlite3

from .errors import invalid


def connect(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=4)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('PRAGMA busy_timeout=4000')
    return db


@contextmanager
def transaction(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
    except BaseException:
        db.rollback()
        raise
    else:
        db.commit()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def key(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,47}', value):
        raise invalid(label + ' must be a station identifier of at most 48 characters')
    return value


def text(value, label, limit):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise invalid(f'{label} must contain 1–{limit} characters')
    return value.strip()


def number(value, label, low, high):
    if type(value) is not int or not low <= value <= high:
        raise invalid(f'{label} must be an integer in [{low}, {high}]')
    return value


def fields(data, required=(), optional=()):
    if not isinstance(data, dict):
        raise invalid('operation body must be an object')
    absent = sorted(set(required) - data.keys())
    extra = sorted(data.keys() - set(required) - set(optional))
    if absent or extra:
        raise invalid(f'missing fields {absent}; unexpected fields {extra}')
