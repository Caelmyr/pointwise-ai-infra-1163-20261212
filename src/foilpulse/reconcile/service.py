from collections import Counter

from .api import check_checkpoints, check_deliveries, checkpoints, inventory, ledger_frame, lineage_index, material_deltas
from .contracts import case


def verify(db, body):
    name, specimen = case(body)
    frame = ledger_frame(db, name, specimen)
    issues = check_deliveries(frame)
    issues.extend(check_checkpoints(frame, checkpoints(db, frame)))
    return {'run': name, 'specimen': specimen, 'valid': not issues, 'issues': [item.view() for item in issues],
            'receipts_checked': len(frame['receipts'])}


def traveler(db, body):
    name, specimen = case(body)
    frame = ledger_frame(db, name, specimen)
    view = inventory(frame)
    counts = Counter(row['state'] for row in view)
    return {'run': name, 'specimen': specimen, 'stock': len(frame['stock']), 'stage': frame['stage'],
            'totals': {label: counts[label] for label in ('ready', 'held', 'issued')}, 'inventory': view}


def lineage(db, body):
    name, specimen = case(body)
    frame = ledger_frame(db, name, specimen)
    by_serial = lineage_index(frame)
    return {'run': name, 'specimen': specimen, 'backings': [entry for _, entry in sorted(by_serial.items())]}


def custody(db, body):
    name, specimen = case(body)
    frame = ledger_frame(db, name, specimen)
    history = checkpoints(db, frame)
    issued = sorted((row['seq'], row['order']['request'], row['package']['part']) for row in frame['receipts'])
    retained = [{'seq': seq, 'request': request, 'part': part, 'posted': seq in history}
                for seq, request, part in issued]
    return {'run': name, 'specimen': specimen, 'deliveries': retained,
            'sealed': frame['run']['closed_digest'] is not None, 'staged': frame['stage'] is not None}


def inventory_balance(db, body):
    name, specimen = case(body)
    frame = ledger_frame(db, name, specimen)
    totals = Counter()
    for row in inventory(frame):
        totals[row['state']] += len(row['package']['faces'])
    physical = sum(len(spec.faces) for spec in frame['stock'].values())
    staged = sum(totals.values())
    return {'run': name, 'specimen': specimen, 'original_faces': physical, 'staged_faces': staged,
            'in_storage': physical - staged, 'available_faces': totals['ready'],
            'restricted_faces': totals['held'], 'issued_faces': totals['issued']}


def backing_balance(db, body):
    name, specimen = case(body)
    frame = ledger_frame(db, name, specimen)
    return {'run': name, 'specimen': specimen, 'backings': material_deltas(frame)}
