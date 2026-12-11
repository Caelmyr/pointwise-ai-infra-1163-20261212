from ..errors import Refusal, missing
from ..report.api import clearance, evidence_test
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
    digest TEXT NOT NULL, seq INTEGER NOT NULL REFERENCES journal(seq),
    basis TEXT NOT NULL DEFAULT 'manual', p_n INTEGER, p_d INTEGER
);
'''


def migrate(db):
    """Add automatic-preparation columns to dockets created by older builds.

    Fresh databases create the full table from SCHEMA, so the additive ALTERs
    are no-ops there; older files pick the columns up in place.
    """
    columns = {row['name'] for row in db.execute('PRAGMA table_info(staging)')}
    if 'basis' not in columns:
        db.execute("ALTER TABLE staging ADD COLUMN basis TEXT NOT NULL DEFAULT 'manual'")
    if 'p_n' not in columns:
        db.execute('ALTER TABLE staging ADD COLUMN p_n INTEGER')
    if 'p_d' not in columns:
        db.execute('ALTER TABLE staging ADD COLUMN p_d INTEGER')


def stage_info(db, name):
    row = db.execute('SELECT policy, digest, seq, basis, p_n, p_d FROM staging WHERE docket=?', (name,)).fetchone()
    if row is None:
        return None
    result = dict(row)
    result['tail_probability'] = [result.pop('p_n'), result.pop('p_d')] if result['p_n'] is not None else None
    return result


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
    db.execute('INSERT INTO staging(docket, policy, digest, seq, basis) VALUES (?,?,?,?,?)',
               (name, policy, proof['digest'], seq, 'manual'))
    return stage_info(db, name)


# Automatic preparation is fixed: every original is split into two
# independently deliverable single-face packages. Keeping the whole film is the
# option left to manual staging; splitting lets narrow tip readers take a face
# while the cost is that no continuous-seam (seam reader) article survives.
AUTO_POLICY = 'split'


def auto_stage_stock(db, name):
    """Prepare stock solely from the sealed statistical evidence.

    No reviewer signature is consulted. The docket must be sealed, its exact
    witness tail must be within the registered alpha, and originals must be on
    hand. The irreversible preparation and its statistical basis are recorded
    in the staging ledger and the custody journal.
    """
    run = docket(db, name)
    existing = stage_info(db, name)
    if existing is not None:
        if existing['basis'] != 'auto':
            raise Refusal('prepared', 'manual physical preparation has already started')
        return existing
    evidence = evidence_test(db, name)
    if not evidence['sealed']:
        raise Refusal('unsealed', 'the docket has no sealed measurements')
    if evidence['auto_release'] != 'allowed':
        raise Refusal('auto-release-denied',
                      f"witness tail {evidence['tail_fraction']} fails alpha {evidence['alpha'][0]}/{evidence['alpha'][1]}")
    if not originals(db, name):
        raise Refusal('no-stock', 'there are no originals on this docket')
    tail = evidence['tail_probability']
    details = {'policy': AUTO_POLICY, 'digest': evidence['digest'], 'basis': 'auto',
               'tail_probability': tail, 'alpha': evidence['alpha']}
    seq = post(db, name, 'auto-stage', details)
    db.execute('INSERT INTO staging(docket, policy, digest, seq, basis, p_n, p_d) VALUES (?,?,?,?,?,?,?)',
               (name, AUTO_POLICY, evidence['digest'], seq, 'auto', tail[0], tail[1]))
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
