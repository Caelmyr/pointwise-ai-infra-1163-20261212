from ..ledger import fields, key
from ..runs.api import target
from .api import accept, fixture_register, read_round, seal_comparison, stamp, window
from .contracts import RoundWindow, tray


def observe(db, body):
    name, incoming = tray(body)
    accepted, count = accept(db, name, incoming)
    return {'run': name, 'accepted': accepted, 'replayed': len(incoming) - accepted, 'rounds': count}


def observations(db, body):
    return window(db, RoundWindow.parse(body))


def fixtures(db, body):
    name = target(body)
    return {'run': name, 'fixtures': fixture_register(db, name)}


def exposure(db, body):
    fields(body, ('run', 'round'))
    name = key(body['run'], 'run')
    return {'run': name, 'round': read_round(db, name, key(body['round'], 'round'))}


def seal(db, body):
    name = target(body)
    return {'run': name, 'digest': stamp(db, name)}


def compare_seals(db, body):
    fields(body, ('run', 'other'))
    return seal_comparison(db, key(body['run'], 'run'), key(body['other'], 'other'))
