from foilpulse.errors import Refusal

from tests.support import LabCase


class TestDispatch(LabCase):
    def test_common_scan_ships_intact_footprint(self):
        run = self.issue_setup('intact')
        receipt = self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'scan', 'face': 'left'})['receipt']
        self.assertEqual(['L1', 'R1'], [row['backing'] for row in receipt['package']['faces']])

    def test_tip_ships_one_split_face(self):
        run = self.issue_setup('split')
        receipt = self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'tip', 'face': 'left'})['receipt']
        self.assertEqual(['L1'], [row['backing'] for row in receipt['package']['faces']])

    def test_seam_rejects_split(self):
        run = self.issue_setup('split')
        with self.assertRaises(Refusal):
            self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'seam', 'face': 'left'})

    def test_request_replay_returns_same_receipt(self):
        run = self.issue_setup('intact')
        body = {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'scan', 'face': 'left'}
        first = self.lab.run('claim', body)
        self.assertEqual(first, self.lab.run('claim', body))

    def test_request_conflict_is_rejected(self):
        run = self.issue_setup('intact')
        self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'scan', 'face': 'left'})
        with self.assertRaises(Refusal):
            self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S2', 'reader': 'scan', 'face': 'left'})

    def test_second_intact_request_cannot_reissue_the_other_face(self):
        run = self.issue_setup('intact')
        request = {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'scan', 'face': 'left'}
        first = self.lab.run('claim', request)['receipt']
        with self.assertRaisesRegex(Refusal, 'already been issued'):
            self.lab.run('claim', request | {'request': 'q2', 'face': 'right'})
        self.assertEqual({'receipt': first}, self.lab.run('issued', {'run': run, 'request': 'q1'}))
        labels = self.lab.run('shipping-manifest', {'run': run, 'specimen': 'S1'})['labels']
        self.assertEqual(1, len(labels))
        self.assertEqual(['L1', 'R1'], labels[0]['backings'])
        self.assertEqual(['left'], labels[0]['showing'])
        self.assertEqual({'left': 1, 'right': 1}, self.lab.run('reader-issues', {'run': run, 'reader': 'scan'})['issued_faces'])

    def test_split_issues_are_independent_and_page_by_sequence(self):
        run = self.issue_setup('split')
        args = {'run': run, 'specimen': 'S1', 'reader': 'tip'}
        for side in ('right', 'left'):
            self.lab.run('claim', args | {'request': 'q-' + side, 'face': side})
        page = self.lab.run('receipts', {'run': run, 'limit': 1, 'specimen': 'S1'})
        self.assertTrue(page['more'])
        self.assertEqual('right', page['receipts'][0]['package']['part'])
        tail = self.lab.run('receipts', {'run': run, 'limit': 1, 'after': page['after']})
        self.assertFalse(tail['more'])
        self.assertEqual('left', tail['receipts'][0]['package']['part'])
        self.assertGreater(tail['after'], page['after'])
        counts = self.lab.run('reader-issues', {'run': run, 'reader': 'tip'})
        self.assertEqual(2, counts['units'])
        self.assertEqual(2, counts['receipts'])

    def test_failed_reader_does_not_post_journal_or_consume_original(self):
        run = self.issue_setup('intact')
        request = {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'tip', 'face': 'left'}
        before = self.lab.run('activity', {'run': run})['total']
        with self.assertRaises(Refusal) as caught:
            self.lab.run('claim', request)
        self.assertEqual('reader-shape', caught.exception.code)
        self.assertEqual(before, self.lab.run('activity', {'run': run})['total'])
        self.assertEqual([], self.lab.run('receipts', {'run': run})['receipts'])
        sent = self.lab.run('claim', request | {'reader': 'seam'})['receipt']
        self.assertEqual(['left', 'right'], sent['showing'])
        self.assertEqual('whole', sent['package']['part'])
        self.assertEqual(before + 1, self.lab.run('activity', {'run': run})['total'])
