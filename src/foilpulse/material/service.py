from ..report.api import evidence_test
from ..runs.api import docket
from ..runs.api import target
from .api import auto_stage_stock, load_stock, originals, split_stock, stage_info, stage_stock
from .contracts import dressing, loading


def load(db, body):
    name, incoming = loading(body)
    fresh, count = load_stock(db, name, incoming)
    return {'run': name, 'accepted': fresh, 'replayed': len(incoming) - fresh, 'stock': count}


def stage(db, body):
    name, policy = dressing(body)
    return {'run': name, 'stage': stage_stock(db, name, policy)}


def auto_stage(db, body):
    name = target(body)
    record = auto_stage_stock(db, name)
    return {'run': name, 'stage': record, 'evidence': evidence_test(db, name)}


def pieces(db, body):
    name = target(body)
    docket(db, name)
    stock = originals(db, name)
    stage_record = stage_info(db, name)
    return {'run': name, 'stage': stage_record, 'specimens': [item.view() for item in stock.values()],
            'packages': [item.view() for item in split_stock(stock, stage_record)]}


def package_labels(db, body):
    name = target(body)
    docket(db, name)
    stage_record = stage_info(db, name)
    packages = split_stock(originals(db, name), stage_record)
    labels = [{'specimen': item.specimen, 'part': item.part, 'width': item.width,
               'backing_line': '+'.join(face.backing for face in item.faces)} for item in packages]
    return {'run': name, 'seal': stage_record['digest'] if stage_record else None, 'labels': labels}


def specimen_card(db, body):
    from ..errors import missing
    from ..ledger import fields, key

    fields(body, ('run', 'specimen'))
    name, ident = key(body['run'], 'run'), key(body['specimen'], 'specimen')
    docket(db, name)
    original = originals(db, name).get(ident)
    if original is None:
        raise missing('specimen ' + ident)
    stage_record = stage_info(db, name)
    return {'run': name, 'original': original.view(), 'stage': stage_record,
            'packages': [piece.view() for piece in split_stock({ident: original}, stage_record)]}
