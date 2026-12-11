import json
from fractions import Fraction

from ..errors import Refusal, invalid, missing
from ..ledger import encode, fields, key, number, text
from dataclasses import dataclass


@dataclass(frozen=True)
class Docket:
    identifier: str
    label: str
    alpha: Fraction

    @classmethod
    def parse(cls, body):
        fields(body, ('run', 'label'), ('alpha',))
        alpha = body.get('alpha', [1, 10])
        if not isinstance(alpha, list) or len(alpha) != 2:
            raise invalid('alpha must be a numerator and denominator pair')
        denominator = number(alpha[1], 'alpha denominator', 2, 10000)
        numerator = number(alpha[0], 'alpha numerator', 1, denominator - 1)
        return cls(key(body['run'], 'run'), text(body['label'], 'label', 100), Fraction(numerator, denominator))

    def view(self):
        return {'run': self.identifier, 'label': self.label,
                'alpha': [self.alpha.numerator, self.alpha.denominator]}


def target(body):
    fields(body, ('run',))
    return key(body['run'], 'run')


JOURNAL_OPERATIONS = frozenset({'register', 'observe', 'seal', 'approve', 'load', 'stage', 'auto-stage',
                                'mount', 'hold', 'claim'})


@dataclass(frozen=True)
class JournalWindow:
    name: str
    after: int
    through: int | None
    limit: int
    operations: tuple

    @classmethod
    def parse(cls, data):
        fields(data, ('run',), ('after', 'through', 'limit', 'operations'))
        after = number(data.get('after', 0), 'after', 0, 2**63 - 1)
        upper = data.get('through')
        through = number(upper, 'through', after, 2**63 - 1) if upper is not None else None
        limit = number(data.get('limit', 100), 'limit', 1, 200)
        ops = data.get('operations', [])
        if not isinstance(ops, list) or len(ops) > len(JOURNAL_OPERATIONS):
            raise invalid('operations must be a list of journal operation names')
        if any(not isinstance(op, str) or op not in JOURNAL_OPERATIONS for op in ops):
            raise invalid('unrecognized journal operation')
        return cls(key(data['run'], 'run'), after, through, limit, tuple(sorted(set(ops))))


@dataclass(frozen=True)
class JournalEntry:
    seq: int
    operation: str
    details: dict

    def view(self):
        return {'seq': self.seq, 'operation': self.operation, 'details': self.details}


SCHEMA = '''
CREATE TABLE IF NOT EXISTS dockets (
    name TEXT PRIMARY KEY, label TEXT NOT NULL, alpha_n INTEGER NOT NULL,
    alpha_d INTEGER NOT NULL, closed_digest TEXT
);
CREATE TABLE IF NOT EXISTS journal (
    seq INTEGER PRIMARY KEY, docket TEXT NOT NULL REFERENCES dockets(name),
    operation TEXT NOT NULL, details TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS docket_timeline ON journal(docket, seq);
'''


def docket(db, name):
    record = db.execute('SELECT * FROM dockets WHERE name=?', (name,)).fetchone()
    if record is None:
        raise missing('docket ' + name)
    return record


def as_view(record):
    result = Docket(record['name'], record['label'], Fraction(record['alpha_n'], record['alpha_d'])).view()
    result.update(phase='sealed' if record['closed_digest'] else 'collecting', digest=record['closed_digest'])
    return result


def post(db, name, operation, details):
    cursor = db.execute('INSERT INTO journal(docket, operation, details) VALUES (?, ?, ?)',
                        (name, operation, encode(details)))
    return cursor.lastrowid


def opening(db, cfg):
    existing = db.execute('SELECT * FROM dockets WHERE name=?', (cfg.identifier,)).fetchone()
    if existing is not None:
        values = as_view(existing)
        if any(values[field] != value for field, value in cfg.view().items()):
            raise Refusal('docket-conflict', 'docket identifier already has a different registration')
        return as_view(existing)
    db.execute('INSERT INTO dockets(name,label,alpha_n,alpha_d) VALUES (?,?,?,?)',
               (cfg.identifier, cfg.label, cfg.alpha.numerator, cfg.alpha.denominator))
    post(db, cfg.identifier, 'register', cfg.view())
    return as_view(docket(db, cfg.identifier))


def journal_window(db, request):
    docket(db, request.name)
    through = request.through
    if through is None:
        newest = db.execute('SELECT coalesce(max(seq), 0) FROM journal WHERE docket=?', (request.name,)).fetchone()[0]
        through = max(newest, request.after)
    parameters = [request.name, request.after, through]
    match = ''
    if request.operations:
        placeholders = ','.join('?' for _ in request.operations)
        match = f' AND operation IN ({placeholders})'
        parameters.extend(request.operations)
    parameters.append(request.limit + 1)
    found = list(db.execute('SELECT seq, operation, details FROM journal WHERE docket=? AND seq>? AND seq<=?'
                            + match + ' ORDER BY seq LIMIT ?', parameters))
    page = [{'seq': row['seq'], 'operation': row['operation'], 'details': json.loads(row['details'])}
            for row in found[:request.limit]]
    return {'run': request.name, 'entries': page, 'through': through,
            'after': page[-1]['seq'] if page else request.after, 'more': len(found) > request.limit}


def journal_counts(db, name):
    docket(db, name)
    rows = db.execute('SELECT operation, count(*) AS count, max(seq) AS latest '
                      'FROM journal WHERE docket=? GROUP BY operation ORDER BY latest', (name,))
    return [dict(row) for row in rows]


def journal_frame(db, name):
    return {row['seq']: JournalEntry(row['seq'], row['operation'], json.loads(row['details']))
            for row in db.execute('SELECT seq, operation, details FROM journal WHERE docket=? ORDER BY seq', (name,))}


def journal_entry(db, name, seq):
    docket(db, name)
    row = db.execute('SELECT seq, operation, details FROM journal WHERE docket=? AND seq=?', (name, seq)).fetchone()
    if row is None:
        raise missing('journal entry ' + str(seq))
    return {'run': name, 'seq': row['seq'], 'operation': row['operation'], 'details': json.loads(row['details'])}
