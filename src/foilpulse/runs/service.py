from ..ledger import fields, key, number
from .api import Docket, JournalWindow, target, as_view, docket, journal_counts, journal_entry, journal_window, opening


def register(db, body):
    return opening(db, Docket.parse(body))


def status(db, body):
    return as_view(docket(db, target(body)))


def events(db, body):
    return journal_window(db, JournalWindow.parse(body))


def activity(db, body):
    name = target(body)
    counts = journal_counts(db, name)
    return {'run': name, 'activity': counts, 'total': sum(item['count'] for item in counts)}


def directory(db, body):
    fields(body, (), ('after', 'limit'))
    after = body.get('after', '')
    if after:
        after = key(after, 'after')
    limit = number(body.get('limit', 40), 'limit', 1, 200)
    rows = list(db.execute('SELECT * FROM dockets WHERE name>? ORDER BY name LIMIT ?', (after, limit + 1)))
    page = [as_view(row) for row in rows[:limit]]
    return {'dockets': page, 'after': page[-1]['run'] if page else after, 'more': len(rows) > limit}


def event(db, body):
    fields(body, ('run', 'seq'))
    return journal_entry(db, key(body['run'], 'run'), number(body['seq'], 'seq', 1, 2**63 - 1))
