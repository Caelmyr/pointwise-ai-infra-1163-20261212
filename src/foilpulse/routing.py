from dataclasses import dataclass

from .dispatch import api as dispatch_db, service as dispatch
from .errors import missing
from .ledger import connect, transaction
from .material import api as material_db, service as material
from .reader import api as reader_db, service as reader
from .reconcile import service as reconcile
from .report import api as report_db, service as report
from .rounds import api as rounds_db, service as rounds
from .runs import api as runs_db, service as runs


@dataclass(frozen=True)
class Route:
    handle: object
    summary: str


ROUTES = {
    'register': Route(runs.register, 'open a witness docket'),
    'status': Route(runs.status, 'read a docket and its observation seal'),
    'events': Route(runs.events, 'page across the docket custody journal'),
    'directory': Route(runs.directory, 'show the local docket directory'),
    'observe': Route(rounds.observe, 'file a tray of exposure rounds'),
    'observations': Route(rounds.observations, 'review original exposure counts'),
    'seal': Route(rounds.seal, 'seal the observation log'),
    'assess': Route(report.assess, 'show the evidence comparison'),
    'approve': Route(report.approve, 'attach a lab reviewer signature'),
    'release': Route(report.release, 'read the docket clearance'),
    'load': Route(material.load, 'put original specimens into the docket'),
    'stage': Route(material.stage, 'physically prepare the originals'),
    'auto-stage': Route(material.auto_stage, 'prepare originals automatically from the sealed evidence'),
    'pieces': Route(material.pieces, 'list original and staged packages'),
    'mount': Route(reader.mount, 'install an inspection reader'),
    'hold': Route(reader.hold, 'quarantine a backing serial'),
    'readers': Route(reader.readers, 'show the docket readers and holds'),
    'claim': Route(dispatch.claim, 'receive an original or one separated face'),
    'issued': Route(dispatch.issued, 'look up a physical receipt'),
    'receipts': Route(dispatch.receipts, 'page through committed physical receipts'),
    'traveler': Route(reconcile.traveler, 'reconcile prepared pieces with physical issues'),
    'verify': Route(reconcile.verify, 'verify physical custody for the docket'),
    'lineage': Route(reconcile.lineage, 'map backing identities to specimen faces'),
    'activity': Route(runs.activity, 'count journal activity by operation'),
    'exposure': Route(rounds.exposure, 'read one exposure record'),
    'fixtures': Route(rounds.fixtures, 'view coverage by exposure fixture'),
    'comparison-table': Route(report.comparison_table, 'read a tabular evidence summary'),
    'release-sheet': Route(report.release_sheet, 'read seal and signoff together'),
    'package-labels': Route(material.package_labels, 'print physical preparation labels'),
    'aperture': Route(reader.aperture, 'check package fit without receiving it'),
    'backing-status': Route(reader.backing_status, 'find all faces carrying one backing serial'),
    'shipping-manifest': Route(dispatch.shipping_manifest, 'list physical receipt labels'),
    'custody': Route(reconcile.custody, 'read receipt and journal cross-references'),
    'event': Route(runs.event, 'read one custody journal entry'),
    'compare-seals': Route(rounds.compare_seals, 'compare two sealed observation logs'),
    'review-comparison': Route(report.review_comparison, 'compare the bases of two clearances'),
    'hold-register': Route(reader.hold_register, 'count originals tied to registered holds'),
    'reader-issues': Route(dispatch.reader_issues, 'sum physical faces issued at a reader'),
    'specimen-card': Route(material.specimen_card, 'view one original and its prepared packages'),
    'backing-balance': Route(reconcile.backing_balance, 'balance custody by backing identity'),
    'inventory-balance': Route(reconcile.inventory_balance, 'count original faces by custody state'),
}


class Lab:
    def __init__(self, path):
        self.db = connect(path)
        for module in (runs_db, rounds_db, report_db, material_db, reader_db, dispatch_db):
            self.db.executescript(module.SCHEMA)
        material_db.migrate(self.db)

    def run(self, command, data):
        route = ROUTES.get(command)
        if route is None:
            raise missing('operation ' + command)
        with transaction(self.db):
            return route.handle(self.db, data)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.db.close()


def catalog():
    return [{'operation': name, 'summary': route.summary} for name, route in sorted(ROUTES.items())]
