from ..errors import Refusal, missing
from ..report.api import clearance
from ..runs.api import docket, post
from .contracts import Face, Package, Specimen

SCHEMA = '''
CREATE TABLE IF NOT EXISTS faces (
    docket TEXT NOT NULL REFERENCES dockets(name), specimen TEXT NOT NULL,
    face TEXT NOT NULL, backing TEXT NOT NULL, width INTEGER NOT NULL, impression TEXT NOT NULL,
    PRIMARY KEY(docket, specimen, face)
);
CREATE INDEX IF NOT EXISTS backing_index ON faces(docket, backing);
CREATE TABLE IF NOT EXISTS staging (
    docket TEXT PRIMARY KEY REFERENCES dockets(name), policy TEXT NOT NULL,
    digest TEXT NOT NULL, seq INTEGER NOT NULL REFERENCES journal(seq)
);
'''


def stage_info(db, name):
    row = db.execute('SELECT policy, digest, seq FROM staging WHERE docket=?', (name,)).fetchone()
    return dict(row) if row is not None else None


def originals(db, name):
    grouped = {}
    for row in db.execute('SELECT specimen, face, backing, width, impression FROM faces WHERE docket=? ORDER BY specimen, face', (name,)):
        grouped.setdefault(row['specimen'], []).append(Face(*tuple(row)[1:]))
    return {specimen: Specimen(specimen, tuple(faces)) for specimen, faces in grouped.items()}


def load_stock(db, name, specimens):
    docket(db, name)
    staged = stage_info(db, name)
    stock = originals(db, name)
    new = []
    for specimen in specimens:
        prior = stock.get(specimen.name)
        if prior is not None:
            if prior != specimen:
                raise Refusal('specimen-conflict', 'different physical record for ' + specimen.name)
            continue
        if staged is not None:
            raise Refusal('prepared', 'staged dockets accept exact specimen retries only')
        stock[specimen.name] = specimen
        new.append(specimen)
    if len(stock) > 96:
        raise Refusal('stock-capacity', 'one docket holds at most 96 specimens')
    for specimen in new:
        db.executemany('INSERT INTO faces VALUES (?,?,?,?,?,?)',
                       [(name, specimen.name, face.name, face.backing, face.width, face.impression)
                        for face in specimen.faces])
    if new:
        post(db, name, 'load', {'specimens': sorted(item.name for item in new)})
    return len(new), len(stock)


def stage_stock(db, name, policy):
    run = docket(db, name)
    existing = stage_info(db, name)
    if existing is not None:
        if existing['policy'] != policy:
            raise Refusal('prepared', 'physical preparation has already started')
        return existing
    proof = clearance(db, name)
    if proof is None or proof['digest'] != run['closed_digest']:
        raise Refusal('unsigned', 'release the sealed docket before preparing originals')
    if not originals(db, name):
        raise Refusal('no-stock', 'there are no originals on this docket')
    seq = post(db, name, 'stage', {'policy': policy, 'digest': proof['digest']})
    db.execute('INSERT INTO staging VALUES (?,?,?,?)', (name, policy, proof['digest'], seq))
    return stage_info(db, name)


def split_stock(stock, stage):
    if stage is None:
        return []
    result = []
    for specimen in stock.values():
        if stage['policy'] == 'intact':
            result.append(Package(specimen.name, 'whole', specimen.faces))
        else:
            result.extend(Package(specimen.name, face.name, (face,)) for face in specimen.faces)
    return result


def choose(db, name, specimen, face):
    stage = stage_info(db, name)
    if stage is None:
        raise Refusal('unstaged', 'the originals are still in storage')
    stock = originals(db, name)
    if specimen not in stock:
        raise missing('specimen ' + specimen)
    return next(pack for pack in split_stock({specimen: stock[specimen]}, stage)
                if any(part.name == face for part in pack.faces))


def known_backing(db, name, serial):
    return db.execute('SELECT 1 FROM faces WHERE docket=? AND backing=?', (name, serial)).fetchone() is not None


def backing_faces(db, name, serial):
    rows = db.execute('SELECT specimen, face FROM faces WHERE docket=? AND backing=? ORDER BY specimen, face',
                      (name, serial))
    return [dict(row) for row in rows]
