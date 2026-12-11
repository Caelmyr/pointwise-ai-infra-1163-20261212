from pathlib import Path

from foilpulse.errors import Refusal
from foilpulse.routing import Lab

from tests.support import LabCase
from tests.test_auto_stage import CHECK_DOCKET_1, rounds_payload, specimen


class TestIsolationReopen(LabCase):
    on_disk = True

    def build(self, lab, run='quarantine'):
        lab.run('register', {'run': run, 'label': 'isolation line', 'alpha': [1, 10]})
        lab.run('observe', {'run': run, **rounds_payload(CHECK_DOCKET_1)})
        lab.run('seal', {'run': run})
        # Both originals come from one backing batch; each face still keeps its
        # own backing serial.
        lab.run('load', {'run': run, 'specimens': [
            specimen('S1', 'batch-L-01', 'batch-R-01'),
            specimen('S2', 'batch-L-02', 'batch-R-02')]})
        lab.run('mount', {'run': run, 'reader': 'scan', 'mode': 'scan', 'limit': 60})
        lab.run('mount', {'run': run, 'reader': 'tip', 'mode': 'tip', 'limit': 11})
        lab.run('mount', {'run': run, 'reader': 'seam', 'mode': 'seam', 'limit': 60})
        lab.run('auto-stage', {'run': run})
        return run

    def test_hold_after_prior_issue_blocks_new_issue_across_reopen(self):
        with Lab(self.path) as lab:
            run = self.build(lab)
            first_order = {'run': run, 'request': 'ticket-one', 'specimen': 'S1',
                           'reader': 'scan', 'face': 'left'}
            first = lab.run('claim', first_order)['receipt']
            self.assertEqual(['batch-L-01'], [face['backing'] for face in first['package']['faces']])
            self.assertEqual(['left'], first['showing'])
            # A new hold is legal while the docket remains active.
            lab.run('hold', {'run': run, 'backing': 'batch-R-02', 'cause': 'edge delamination'})
            activity_before_close = lab.run('activity', {'run': run})['total']

        # Reopen the same physical database and continue receiving.
        with Lab(self.path) as lab:
            run = 'quarantine'
            # The original receipt replays byte-for-byte and creates no new claim.
            replayed = lab.run('claim', first_order)['receipt']
            self.assertEqual(first, replayed)
            self.assertEqual(activity_before_close, lab.run('activity', {'run': run})['total'])
            self.assertEqual(1, len(lab.run('receipts', {'run': run})['receipts']))

            # A clean single-face package can still be newly issued.
            clean = lab.run('claim', {'run': run, 'request': 'ticket-two', 'specimen': 'S2',
                                      'reader': 'scan', 'face': 'left'})['receipt']
            self.assertEqual(['batch-L-02'], [face['backing'] for face in clean['package']['faces']])

            # The held face is refused and consumes neither journal nor stock.
            before = lab.run('activity', {'run': run})['total']
            with self.assertRaises(Refusal) as caught:
                lab.run('claim', {'run': run, 'request': 'ticket-three', 'specimen': 'S2',
                                  'reader': 'scan', 'face': 'right'})
            self.assertEqual('backing-held', caught.exception.code)
            self.assertEqual(before, lab.run('activity', {'run': run})['total'])
            receipts = lab.run('receipts', {'run': run})['receipts']
            self.assertEqual(2, len(receipts))
            issued_parts = sorted((row['order']['specimen'], row['package']['part']) for row in receipts)
            self.assertEqual([('S1', 'left'), ('S2', 'left')], issued_parts)

            # Reconciliation, footprints and balances all agree with the holds.
            report = lab.run('verify', {'run': run})
            self.assertTrue(report['valid'])
            self.assertEqual(2, report['receipts_checked'])
            traveler = lab.run('traveler', {'run': run})
            self.assertEqual({'ready': 1, 'held': 1, 'issued': 2}, traveler['totals'])
            inventory = {row['package']['part'] + ':' + row['package']['specimen']: row['state']
                         for row in traveler['inventory']}
            self.assertEqual('held', inventory['right:S2'])
            self.assertEqual('ready', inventory['right:S1'])
            balance = lab.run('backing-balance', {'run': run})['backings']
            held_line = next(row for row in balance if row['backing'] == 'batch-R-02')
            self.assertEqual({'backing': 'batch-R-02', 'supplied': 1, 'ready': 0,
                              'issued': 0, 'held': 1}, held_line)
            faces = lab.run('inventory-balance', {'run': run})
            self.assertEqual(4, faces['staged_faces'])
            self.assertEqual(2, faces['issued_faces'])
            self.assertEqual(1, faces['restricted_faces'])
            self.assertEqual(1, faces['available_faces'])

    def test_visible_face_request_differs_from_full_footprint_judgement(self):
        # An intact package carries both faces even though the recipient asked
        # to view only the left one. The hold on the hidden right backing must
        # still stop the new issue, judged against the full issued footprint.
        with Lab(self.path) as lab:
            run = self.ref_intact(lab, 'footprint')
            lab.run('hold', {'run': run, 'backing': 'R1', 'cause': 'surface peel'})
            before = lab.run('activity', {'run': run})['total']
            with self.assertRaises(Refusal) as caught:
                lab.run('claim', {'run': run, 'request': 'hidden-hold', 'specimen': 'S1',
                                  'reader': 'scan', 'face': 'left'})
            self.assertEqual('backing-held', caught.exception.code)
            self.assertEqual(before, lab.run('activity', {'run': run})['total'])
            self.assertEqual([], lab.run('receipts', {'run': run})['receipts'])
            # A clean original can still be newly issued.
            ok = lab.run('claim', {'run': run, 'request': 'clean-issue', 'specimen': 'S2',
                                   'reader': 'scan', 'face': 'left'})['receipt']
            self.assertEqual(['L2', 'R2'], [face['backing'] for face in ok['package']['faces']])

    def ref_intact(self, lab, run):
        lab.run('register', {'run': run, 'label': 'intact footprint'})
        lab.run('observe', {'run': run, 'rounds': [
            {'round': 'r1', 'fixture': 'fixture-a', 'witness_slots': 5, 'control_slots': 4,
             'witness_marks': 3, 'control_marks': 1},
            {'round': 'r2', 'fixture': 'fixture-b', 'witness_slots': 7, 'control_slots': 7,
             'witness_marks': 3, 'control_marks': 1}]})
        digest = lab.run('seal', {'run': run})['digest']
        lab.run('approve', {'run': run, 'digest': digest, 'reviewer': 'reviewer', 'note': 'signed'})
        lab.run('load', {'run': run, 'specimens': [
            {'specimen': 'S1', 'left': {'backing': 'L1', 'width': 20, 'impression': 'I1'},
             'right': {'backing': 'R1', 'width': 22, 'impression': 'I2'}},
            {'specimen': 'S2', 'left': {'backing': 'L2', 'width': 20, 'impression': 'I3'},
             'right': {'backing': 'R2', 'width': 22, 'impression': 'I4'}}]})
        lab.run('mount', {'run': run, 'reader': 'scan', 'mode': 'scan', 'limit': 60})
        lab.run('stage', {'run': run, 'policy': 'intact'})
        return run

    def test_reader_constraints_survive_reopen_alongside_the_hold(self):
        with Lab(self.path) as lab:
            run = self.build(lab, 'readers')
            lab.run('hold', {'run': run, 'backing': 'batch-R-02', 'cause': 'quarantine'})
        with Lab(self.path) as lab:
            run = 'readers'
            # Split pieces can never form a continuous seam.
            with self.assertRaises(Refusal) as caught:
                lab.run('claim', {'run': run, 'request': 'seam-ticket', 'specimen': 'S1',
                                  'reader': 'seam', 'face': 'left'})
            self.assertEqual('reader-shape', caught.exception.code)
            # The narrow tip reader accepts the 10-wide clean face only.
            left = lab.run('aperture', {'run': run, 'specimen': 'S2', 'face': 'left',
                                        'reader': 'tip'})['readers'][0]
            right = lab.run('aperture', {'run': run, 'specimen': 'S1', 'face': 'right',
                                         'reader': 'tip'})['readers'][0]
            self.assertTrue(left['fits'])
            self.assertEqual(1, left['free_width'])
            self.assertFalse(right['fits'])
            self.assertEqual('reader-width', right['error'])
