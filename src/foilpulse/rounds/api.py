import hashlib

from ..errors import Refusal, missing
from ..ledger import encode
from ..runs.api import docket, post
from .contracts import Round


SCHEMA = '''
CREATE TABLE IF NOT EXISTS exposures (
    docket TEXT NOT NULL REFERENCES dockets(name), round TEXT NOT NULL, fixture TEXT NOT NULL,
    witness_slots INTEGER NOT NULL, control_slots INTEGER NOT NULL,
    witness_marks INTEGER NOT NULL, control_marks INTEGER NOT NULL, PRIMARY KEY(docket, round)
);
CREATE INDEX IF NOT EXISTS exposure_fixture ON exposures(docket, fixture, round);
'''
COLUMNS = 'round, fixture, witness_slots, control_slots, witness_marks, control_marks'


def records(db, name, fixture=None):
    if fixture is None:
        return [Round(*row) for row in db.execute(f'SELECT {COLUMNS} FROM exposures WHERE docket=? ORDER BY round', (name,))]
    return [Round(*row) for row in db.execute(f'SELECT {COLUMNS} FROM exposures WHERE docket=? AND fixture=? ORDER BY round',
                                              (name, fixture))]


def accept(db, name, incoming):
    run = docket(db, name)
    stored = {record.name: record for record in records(db, name)}
    batch = []
    for item in incoming:
        current = stored.get(item.name)
        if current is not None:
            if current != item:
                raise Refusal('round-conflict', 'different measurements for ' + item.name)
            continue
        if run['closed_digest'] is not None:
            raise Refusal('sealed', 'sealed dockets accept exact retries only')
        stored[item.name] = item
        batch.append(item)
    if len(stored) > 256:
        raise Refusal('capacity', 'one docket can contain up to 256 rounds')
    db.executemany('INSERT INTO exposures VALUES (?, ?, ?, ?, ?, ?, ?)', [(name, *item.values()) for item in batch])
    if batch:
        post(db, name, 'observe', {'rounds': sorted(item.name for item in batch)})
    return len(batch), len(stored)


def stamp(db, name):
    run = docket(db, name)
    if run['closed_digest'] is not None:
        return run['closed_digest']
    observations = records(db, name)
    if not observations:
        raise Refusal('empty-docket', 'at least one exposure round is required')
    data = [row.view() for row in observations]
    digest = hashlib.sha256(encode(data).encode('utf-8')).hexdigest()
    db.execute('UPDATE dockets SET closed_digest=? WHERE name=?', (digest, name))
    post(db, name, 'seal', {'digest': digest, 'rounds': len(data)})
    return digest


def window(db, selection):
    run = docket(db, selection.run)
    rule = 'docket=? AND round>?'
    values = [selection.run, selection.after]
    if selection.fixture is not None:
        rule += ' AND fixture=?'
        values.append(selection.fixture)
    values.append(selection.limit + 1)
    query = f'SELECT {COLUMNS} FROM exposures WHERE {rule} ORDER BY round LIMIT ?'
    rows = list(db.execute(query, values))
    page = [Round(*row).view() for row in rows[:selection.limit]]
    return {'run': selection.run, 'digest': run['closed_digest'], 'fixture': selection.fixture, 'rounds': page,
            'after': page[-1]['round'] if page else selection.after, 'more': len(rows) > selection.limit}


def fixture_register(db, name):
    docket(db, name)
    rows = db.execute('SELECT fixture, count(*) AS rounds, min(round) AS first_round, max(round) AS last_round '
                      'FROM exposures WHERE docket=? GROUP BY fixture ORDER BY fixture', (name,))
    return [dict(row) for row in rows]


def read_round(db, name, ident):
    docket(db, name)
    row = db.execute(f'SELECT {COLUMNS} FROM exposures WHERE docket=? AND round=?', (name, ident)).fetchone()
    if row is None:
        raise missing('exposure round ' + ident)
    return Round(*row).view()


def seal_comparison(db, name, other):
    first = docket(db, name)
    second = docket(db, other)
    if first['closed_digest'] is None or second['closed_digest'] is None:
        raise Refusal('unsealed', 'both observation logs must be sealed')
    left = {entry.name: entry for entry in records(db, name)}
    right = {entry.name: entry for entry in records(db, other)}
    common = left.keys() & right.keys()
    different = sorted(key for key in common if left[key] != right[key])
    return {'run': name, 'other': other, 'digest': first['closed_digest'], 'other_digest': second['closed_digest'],
            'identical': first['closed_digest'] == second['closed_digest'], 'changed': different,
            'only_run': sorted(left.keys() - right.keys()), 'only_other': sorted(right.keys() - left.keys())}
