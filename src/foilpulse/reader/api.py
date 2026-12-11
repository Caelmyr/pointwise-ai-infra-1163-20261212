from ..errors import Refusal, missing
from ..material.api import backing_faces, choose, known_backing
from ..runs.api import docket, post
from .contracts import Station

SCHEMA = '''
CREATE TABLE IF NOT EXISTS stations (
    docket TEXT NOT NULL REFERENCES dockets(name), reader TEXT NOT NULL,
    mode TEXT NOT NULL, width_limit INTEGER NOT NULL, PRIMARY KEY(docket, reader)
);
CREATE TABLE IF NOT EXISTS holds (
    docket TEXT NOT NULL REFERENCES dockets(name), backing TEXT NOT NULL,
    cause TEXT NOT NULL, seq INTEGER NOT NULL REFERENCES journal(seq), PRIMARY KEY(docket, backing)
);
'''


def stations(db, name):
    return [Station(*row) for row in db.execute('SELECT reader, mode, width_limit FROM stations WHERE docket=? ORDER BY reader', (name,))]


def at_station(db, name, ident):
    row = db.execute('SELECT reader, mode, width_limit FROM stations WHERE docket=? AND reader=?', (name, ident)).fetchone()
    if row is None:
        raise missing('reader ' + ident)
    return Station(*row)


def install(db, name, station):
    docket(db, name)
    existing = {item.name: item for item in stations(db, name)}
    if station.name in existing:
        if existing[station.name] != station:
            raise Refusal('reader-conflict', 'reader identifier is already fixed')
        return existing[station.name]
    if len(existing) >= 24:
        raise Refusal('reader-capacity', 'one docket supports 24 readers')
    db.execute('INSERT INTO stations VALUES (?,?,?,?)', (name, station.name, station.mode, station.limit))
    post(db, name, 'mount', station.view())
    return station


def hold_record(db, name, serial):
    row = db.execute('SELECT backing, cause, seq FROM holds WHERE docket=? AND backing=?', (name, serial)).fetchone()
    return dict(row) if row is not None else None


def recorded_holds(db, name):
    return [dict(row) for row in db.execute('SELECT backing, cause, seq FROM holds WHERE docket=? ORDER BY seq', (name,))]


def quarantine(db, name, hold):
    docket(db, name)
    current = hold_record(db, name, hold.serial)
    if current is not None:
        if current['cause'] != hold.cause:
            raise Refusal('hold-conflict', 'the original cause is part of the custody record')
        return current
    if not known_backing(db, name, hold.serial):
        raise missing('backing ' + hold.serial)
    seq = post(db, name, 'hold', hold.view())
    db.execute('INSERT INTO holds VALUES (?,?,?,?)', (name, hold.serial, hold.cause, seq))
    return hold_record(db, name, hold.serial)


def measure_apertures(db, spec):
    docket(db, spec.run)
    package = choose(db, spec.run, spec.specimen, spec.face)
    installed = [at_station(db, spec.run, spec.reader)] if spec.reader else stations(db, spec.run)
    results = []
    for reader in installed:
        row = reader.view()
        try:
            showing = reader.inspect(package, spec.face)
        except Refusal as exc:
            row.update(fits=False, error=exc.code)
        else:
            row.update(fits=True, showing=list(showing), free_width=reader.limit - package.width)
        results.append(row)
    return package, results


def hold_scope(db, name, serial):
    docket(db, name)
    if not known_backing(db, name, serial):
        raise missing('backing ' + serial)
    return {'run': name, 'backing': serial, 'hold': hold_record(db, name, serial),
            'faces': backing_faces(db, name, serial)}


def hold_register(db, name):
    docket(db, name)
    found = db.execute('SELECT holds.backing, cause, seq, count(faces.face) AS matched_faces '
                       'FROM holds LEFT JOIN faces ON holds.docket=faces.docket AND holds.backing=faces.backing '
                       'WHERE holds.docket=? GROUP BY holds.backing, cause, seq ORDER BY seq', (name,))
    return [dict(row) for row in found]
