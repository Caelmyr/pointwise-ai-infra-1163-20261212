from fractions import Fraction

from ..errors import Refusal
from ..probability import tail_probability
from ..rounds.api import records
from ..runs.api import as_view, docket, post
from .contracts import Totals


SCHEMA = '''
CREATE TABLE IF NOT EXISTS releases (
    docket TEXT PRIMARY KEY REFERENCES dockets(name), digest TEXT NOT NULL,
    reviewer TEXT NOT NULL, note TEXT NOT NULL, seq INTEGER NOT NULL REFERENCES journal(seq)
);
'''


def fraction_pair(value):
    return [value.numerator, value.denominator]


def evidence_test(db, name):
    """Exact witness-bias test over the registered exposure rounds.

    The tail is the precise probability that witness marks pooled across the
    independent rounds reach or exceed the observed count. Auto-release needs
    a sealed docket and a tail no greater than the registered alpha.
    """
    run = docket(db, name)
    alpha = Fraction(run['alpha_n'], run['alpha_d'])
    probability, observed, per_round = tail_probability(records(db, name))
    sealed = run['closed_digest'] is not None
    if not sealed:
        decision = 'denied'
        reason = 'unsealed'
    elif probability <= alpha:
        decision = 'allowed'
        reason = 'tail-within-alpha'
    else:
        decision = 'denied'
        reason = 'tail-above-alpha'
    return {'sealed': sealed, 'digest': run['closed_digest'],
            'alpha': [alpha.numerator, alpha.denominator],
            'observed_witness_marks': observed,
            'tail_probability': fraction_pair(probability),
            'tail_fraction': f'{probability.numerator}/{probability.denominator}',
            'rounds': per_round,
            'auto_release': decision, 'reason': reason}


def summary(db, name):
    run = docket(db, name)
    totals = Totals()
    by_fixture = {}
    for row in records(db, name):
        totals = totals.including(row)
        by_fixture[row.fixture] = by_fixture.get(row.fixture, Totals()).including(row)
    return {'run': name, 'digest': run['closed_digest'], 'alpha': [run['alpha_n'], run['alpha_d']],
            'pooled': totals.result(), 'fixtures': {label: value.result() for label, value in sorted(by_fixture.items())}}


def clearance(db, name):
    row = db.execute('SELECT digest, reviewer, note, seq FROM releases WHERE docket=?', (name,)).fetchone()
    return dict(row) if row is not None else None


def seal_required(db, name):
    run = docket(db, name)
    if run['closed_digest'] is None:
        raise Refusal('unsealed', 'the docket has no sealed measurements')
    return run


def sign(db, mark):
    run = seal_required(db, mark.run)
    if run['closed_digest'] != mark.digest:
        raise Refusal('wrong-seal', 'signature digest does not match the sealed measurements')
    current = clearance(db, mark.run)
    if current is not None:
        if any(current[field] != value for field, value in mark.details().items()):
            raise Refusal('signed', 'the original clearance is immutable')
        return current
    seq = post(db, mark.run, 'approve', mark.details())
    db.execute('INSERT INTO releases VALUES (?, ?, ?, ?, ?)', (mark.run, mark.digest, mark.reviewer, mark.note, seq))
    return clearance(db, mark.run)


def bench_rows(view, columns):
    sources = view['fixtures']
    if columns.fixture is not None:
        if columns.fixture not in sources:
            raise Refusal('unknown-fixture', 'no filed exposures for ' + columns.fixture, 404)
        return [(columns.fixture, sources[columns.fixture])]
    return [(None, view['pooled']), *sources.items()]


def table(db, name, columns):
    view = summary(db, name)
    labels = columns.selections()
    info = bench_rows(view, columns)
    return {'run': name, 'digest': view['digest'], 'format': columns.view,
            'columns': ['fixture', *labels], 'rows': [[label, *(row[k] for k in labels)] for label, row in info]}


def clearance_sheet(db, name):
    run = docket(db, name)
    mark = clearance(db, name)
    result = {'run': as_view(run), 'clearance': mark, 'round_count': len(records(db, name))}
    if mark is None:
        result['custody'] = 'awaiting-signature' if run['closed_digest'] else 'awaiting-seal'
    else:
        result['custody'] = 'signed' if mark['digest'] == run['closed_digest'] else 'seal-mismatch'
    return result


def compare_clearances(db, name, other):
    left = clearance_sheet(db, name)
    right = clearance_sheet(db, other)
    a, b = left['clearance'], right['clearance']
    same_contents = (left['run']['digest'] is not None
                     and left['run']['digest'] == right['run']['digest'])
    shared_reviewer = a['reviewer'] if a and b and a['reviewer'] == b['reviewer'] else None
    return {'run': name, 'other': other, 'same_evidence': same_contents, 'shared_reviewer': shared_reviewer,
            'run_phase': left['custody'], 'other_phase': right['custody']}
