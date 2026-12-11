from ..errors import missing
from ..ledger import fields, key
from ..runs.api import docket
from .api import at_reader, deliver, manifest, receipt, receipt_page, specimen_receipts
from .contracts import Order, ReceiptQuery


def claim(db, body):
    return {'receipt': deliver(db, Order.parse(body))}


def issued(db, body):
    fields(body, ('run', 'request'))
    name = key(body['run'], 'run')
    request = key(body['request'], 'request')
    docket(db, name)
    result = receipt(db, name, request)
    if result is None:
        raise missing('receipt ' + request)
    return {'receipt': result}


def receipts(db, body):
    q = ReceiptQuery.parse(body)
    docket(db, q.run)
    if q.specimen is None:
        rows = receipt_page(db, q.run, q.after, q.limit + 1)
    else:
        rows = specimen_receipts(db, q.run, q.specimen, q.after, q.limit + 1)
    page = rows[:q.limit]
    return {'run': q.run, 'receipts': page, 'after': page[-1]['seq'] if page else q.after,
            'more': len(rows) > q.limit}


def shipping_manifest(db, body):
    q = ReceiptQuery.parse(body)
    docket(db, q.run)
    return manifest(db, q.run, q.after, q.limit, q.specimen)


def reader_issues(db, body):
    fields(body, ('run', 'reader'))
    name = key(body['run'], 'run')
    docket(db, name)
    return at_reader(db, name, key(body['reader'], 'reader'))
