from ..ledger import fields, key
from ..runs.api import docket
from ..runs.api import target
from .api import clearance, clearance_sheet, compare_clearances, evidence_test, sign, summary, table
from .contracts import Columns, Signoff


def assess(db, body):
    name = target(body)
    view = summary(db, name)
    gap = view['pooled']['rate_gap']
    if gap is None:
        signal = 'empty'
    elif gap[0] > 0:
        signal = 'witness-higher'
    elif gap[0] < 0:
        signal = 'control-higher'
    else:
        signal = 'level'
    view.update(signal=signal, clearance=clearance(db, name), evidence_test=evidence_test(db, name))
    return view


def approve(db, body):
    mark = Signoff.parse(body)
    return {'run': mark.run, 'clearance': sign(db, mark)}


def release(db, body):
    name = target(body)
    run = docket(db, name)
    return {'run': name, 'digest': run['closed_digest'], 'clearance': clearance(db, name)}


def comparison_table(db, body):
    selected = Columns.parse(body)
    return table(db, key(body['run'], 'run'), selected)


def release_sheet(db, body):
    return clearance_sheet(db, target(body))


def review_comparison(db, body):
    fields(body, ('run', 'other'))
    return compare_clearances(db, key(body['run'], 'run'), key(body['other'], 'other'))
