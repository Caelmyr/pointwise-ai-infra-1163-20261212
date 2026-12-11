from collections import Counter

from ..dispatch.api import receipt_page
from ..errors import Refusal, missing
from ..material.api import originals, split_stock, stage_info
from ..reader.api import recorded_holds, stations
from ..report.api import clearance
from ..runs.api import docket, journal_frame
from .contracts import Issue, package_key, request_name


def ledger_frame(db, name, specimen=None):
    run = docket(db, name)
    stock = originals(db, name)
    if specimen is not None:
        if specimen not in stock:
            raise missing('specimen ' + specimen)
        stock = {specimen: stock[specimen]}
    staged = stage_info(db, name)
    return {'run': run, 'stage': staged, 'clearance': clearance(db, name),
            'stock': stock, 'packages': split_stock(stock, staged),
            'holds': {row['backing']: row for row in recorded_holds(db, name)},
            'stations': {item.name: item for item in stations(db, name)},
            'receipts': [row for row in receipt_page(db, name, 0, 193) if row['order']['specimen'] in stock]}


def check_deliveries(frame):
    issues = []
    stage = frame['stage']
    proof = frame['clearance']
    if stage:
        if stage.get('basis') == 'auto':
            # Automatic preparation is anchored to the sealed digest and the
            # recorded statistical tail; no reviewer signature is required.
            if stage['digest'] != frame['run']['closed_digest']:
                issues.append(Issue('', 'provenance', 'automatic staging is detached from the sealed evidence'))
        elif not proof or stage['digest'] != proof['digest'] or proof['digest'] != frame['run']['closed_digest']:
            issues.append(Issue('', 'provenance', 'staging is detached from the original clearance'))
    by_key = {(item.specimen, item.part): item for item in frame['packages']}
    used = Counter()
    for row in frame['receipts']:
        request = request_name(row)
        order = row['order']
        locator = package_key(row['package'])
        used[locator] += 1
        if used[locator] > 1:
            issues.append(Issue(request, 'double-issue', 'same physical package appears twice'))
        package = by_key.get(locator)
        if package is None or package.view() != row['package'] or order['specimen'] != package.specimen:
            issues.append(Issue(request, 'footprint', 'receipt does not match the prepared original'))
            continue
        if row['seq'] <= stage['seq']:
            issues.append(Issue(request, 'chronology', 'receipt precedes physical preparation'))
        station = frame['stations'].get(order['reader'])
        try:
            showing = list(station.inspect(package, order['face'])) if station is not None else []
        except Refusal:
            showing = []
        if not showing or showing != row['showing'] or station.view() != row['station']:
            issues.append(Issue(request, 'reader', 'receipt does not match the reader aperture'))
        for panel in package.faces:
            hold = frame['holds'].get(panel.backing)
            if hold is not None and hold['seq'] < row['seq']:
                issues.append(Issue(request, 'custody', f'issued after hold on {panel.backing}'))
    return issues


def inventory(frame):
    issued = {package_key(row['package']): row for row in frame['receipts']}
    result = []
    for item in frame['packages']:
        row = issued.get((item.specimen, item.part))
        held = sorted({face.backing for face in item.faces if face.backing in frame['holds']})
        result.append({'package': item.view(), 'request': request_name(row) if row is not None else None,
                       'state': 'issued' if row is not None else 'held' if held else 'ready', 'held_backings': held})
    return result


def checkpoints(db, frame):
    return {seq: (entry.operation, entry.details)
            for seq, entry in journal_frame(db, frame['run']['name']).items()}


def check_checkpoints(frame, journal):
    issues = []
    stage = frame['stage']
    if stage is not None:
        if stage.get('basis') == 'auto':
            expected = ('auto-stage', {'policy': stage['policy'], 'digest': stage['digest'],
                                       'basis': 'auto', 'tail_probability': stage['tail_probability'],
                                       'alpha': [frame['run']['alpha_n'], frame['run']['alpha_d']]})
        else:
            expected = ('stage', {'policy': stage['policy'], 'digest': stage['digest']})
        if journal.get(stage['seq']) != expected:
            issues.append(Issue('', 'stage-journal', 'the staging entry is missing or different'))
    mark = frame['clearance']
    if mark is not None:
        proof = {name: mark[name] for name in ('digest', 'reviewer', 'note')}
        if journal.get(mark['seq']) != ('approve', proof):
            issues.append(Issue('', 'release-journal', 'the original signature journal does not agree'))
    for serial, hold in frame['holds'].items():
        if journal.get(hold['seq']) != ('hold', {'backing': serial, 'cause': hold['cause']}):
            issues.append(Issue('', 'hold-journal', f'backing {serial} hold lacks its matching entry'))
    for row in frame['receipts']:
        name = request_name(row)
        expected = ('claim', {'request': name, 'specimen': row['order']['specimen'], 'part': row['package']['part']})
        if journal.get(row['seq']) != expected:
            issues.append(Issue(name, 'issue-journal', 'receipt has no matching journal entry'))
    return issues


def lineage_index(frame):
    by_serial = {}
    for original in frame['stock'].values():
        for side in original.faces:
            item = by_serial.setdefault(side.backing, {'backing': side.backing, 'specimens': [],
                                                       'hold': frame['holds'].get(side.backing)})
            item['specimens'].append({'specimen': original.name, 'face': side.name})
    return by_serial


def material_deltas(frame):
    result = Counter()
    for row in inventory(frame):
        for face in row['package']['faces']:
            result[face['backing'], row['state']] += 1
    lineage = lineage_index(frame)
    return [{'backing': serial, 'supplied': len(item['specimens']), 'ready': result[serial, 'ready'],
             'issued': result[serial, 'issued'], 'held': result[serial, 'held']}
            for serial, item in sorted(lineage.items())]
