from ..ledger import fields, key
from ..runs.api import docket
from ..runs.api import target
from .api import hold_register as build_register
from .api import hold_scope, install, measure_apertures, quarantine, recorded_holds, stations
from .contracts import ApertureCheck, Hold, Station


def mount(db, body):
    station = Station.parse(body)
    name = key(body['run'], 'run')
    return {'run': name, 'station': install(db, name, station).view()}


def hold(db, body):
    mark = Hold.parse(body)
    name = key(body['run'], 'run')
    return {'run': name, 'hold': quarantine(db, name, mark)}


def readers(db, body):
    name = target(body)
    docket(db, name)
    return {'run': name, 'stations': [station.view() for station in stations(db, name)], 'holds': recorded_holds(db, name)}


def aperture(db, body):
    request = ApertureCheck.parse(body)
    package, measurements = measure_apertures(db, request)
    return {'run': request.run, 'package': package.view(), 'readers': measurements}


def backing_status(db, body):
    fields(body, ('run', 'backing'))
    return hold_scope(db, key(body['run'], 'run'), key(body['backing'], 'backing'))


def hold_register(db, body):
    name = target(body)
    rows = build_register(db, name)
    return {'run': name, 'holds': rows, 'covered_faces': sum(row['matched_faces'] for row in rows)}
