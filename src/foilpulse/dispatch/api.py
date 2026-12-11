from collections import Counter
import json

from ..errors import Refusal
from ..ledger import encode
from ..material.api import choose
from ..reader.api import at_station, hold_record
from ..runs.api import docket, post
from .contracts import Delivery, shipping_label

SCHEMA = '''
CREATE TABLE IF NOT EXISTS receipts (
    docket TEXT NOT NULL REFERENCES dockets(name), request TEXT NOT NULL,
    specimen TEXT NOT NULL, part TEXT NOT NULL, seq INTEGER NOT NULL REFERENCES journal(seq),
    payload TEXT NOT NULL, PRIMARY KEY(docket, request), UNIQUE(docket, specimen, part)
);
CREATE INDEX IF NOT EXISTS receipt_time ON receipts(docket, seq);
'''


def receipt(db, name, request):
    row = db.execute('SELECT payload FROM receipts WHERE docket=? AND request=?', (name, request)).fetchone()
    return json.loads(row['payload']) if row is not None else None


def receipt_page(db, name, after, limit):
    rows = db.execute('SELECT payload FROM receipts WHERE docket=? AND seq>? ORDER BY seq LIMIT ?', (name, after, limit))
    return [json.loads(row['payload']) for row in rows]


def before_shipping(db, name, package):
    # A hold follows the backing identity across every face of the package.
    # The recipient's requested view can differ from the full footprint, so
    # every panel carried out of the desk must be checked, not only the face
    # shown at the reader.
    for panel in package.faces:
        if hold_record(db, name, panel.backing):
            raise Refusal('backing-held', f'backing {panel.backing} is in quarantine')


def deliver(db, order):
    name = order.run
    docket(db, name)
    prior = receipt(db, name, order.request)
    if prior is not None:
        if prior['order'] != order.details():
            raise Refusal('request-conflict', 'request already denotes a different issue')
        return prior
    package = choose(db, name, order.specimen, order.face)
    existing = recorded_issue(db, name, order.specimen, package.part)
    if existing is not None:
        raise Refusal('already-issued', 'physical package has already been issued')
    station = at_station(db, name, order.reader)
    showing = station.inspect(package, order.face)
    before_shipping(db, name, package)
    delivery = Delivery(order, station, package, showing)
    seq = post(db, name, 'claim', {'request': order.request, 'specimen': order.specimen, 'part': package.part})
    payload = delivery.view(seq)
    db.execute('INSERT INTO receipts VALUES (?,?,?,?,?,?)',
               (name, order.request, order.specimen, package.part, seq, encode(payload)))
    return payload


def specimen_receipts(db, name, specimen, after, limit):
    rows = db.execute('SELECT payload FROM receipts WHERE docket=? AND specimen=? AND seq>? ORDER BY seq LIMIT ?',
                      (name, specimen, after, limit))
    return [json.loads(row['payload']) for row in rows]


def recorded_issue(db, name, specimen, part):
    row = db.execute('SELECT request, seq FROM receipts WHERE docket=? AND specimen=? AND part=?',
                     (name, specimen, part)).fetchone()
    return dict(row) if row is not None else None


def manifest(db, name, after, limit, specimen):
    rows = (receipt_page(db, name, after, limit + 1) if specimen is None
            else specimen_receipts(db, name, specimen, after, limit + 1))
    page = rows[:limit]
    return {'run': name, 'labels': [shipping_label(row) for row in page],
            'after': page[-1]['seq'] if page else after, 'more': len(rows) > limit}


def at_reader(db, name, reader):
    station = at_station(db, name, reader)
    rows = [row for row in receipt_page(db, name, 0, 193) if row['station']['reader'] == reader]
    faces = Counter(panel['face'] for row in rows for panel in row['package']['faces'])
    return {'run': name, 'station': station.view(), 'receipts': len(rows),
            'units': sum(faces.values()), 'issued_faces': dict(faces),
            'last_seq': rows[-1]['seq'] if rows else None}
