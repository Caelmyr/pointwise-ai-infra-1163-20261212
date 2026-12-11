from tests.support import LabCase


class TestReconcile(LabCase):
    def test_verified_receipt_is_valid(self):
        run = self.issue_setup('intact')
        self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'scan', 'face': 'left'})
        self.assertTrue(self.lab.run('verify', {'run': run})['valid'])

    def test_hold_is_recorded_in_custody(self):
        run = self.issue_setup('intact')
        self.lab.run('hold', {'run': run, 'backing': 'R2', 'cause': 'adhesion'})
        self.assertEqual('R2', self.lab.run('lineage', {'run': run})['backings'][3]['backing'])

    def test_journal_cross_reference_is_reported(self):
        run = self.issue_setup('split')
        self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'tip', 'face': 'left'})
        self.assertEqual(1, len(self.lab.run('custody', {'run': run})['deliveries']))

    def test_later_hold_does_not_invalidate_prior_receipt(self):
        run = self.issue_setup('intact')
        self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'scan', 'face': 'left'})
        self.lab.run('hold', {'run': run, 'backing': 'L1', 'cause': 'adhesion'})
        report = self.lab.run('verify', {'run': run})
        self.assertTrue(report['valid'])
        self.assertEqual(1, report['receipts_checked'])

    def test_selected_specimen_limits_traveler(self):
        run = self.issue_setup('split')
        view = self.lab.run('traveler', {'run': run, 'specimen': 'S1'})
        self.assertEqual(1, view['stock'])
        self.assertEqual({'ready': 2, 'held': 0, 'issued': 0}, view['totals'])
        self.assertEqual({'S1'}, {item['package']['specimen'] for item in view['inventory']})

    def test_detects_journal_path_diverging_from_receipt(self):
        run = self.issue_setup('split')
        rec = self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'tip', 'face': 'left'})['receipt']
        self.lab.db.execute('UPDATE journal SET details=? WHERE seq=?', ('{}', rec['seq']))
        report = self.lab.run('verify', {'run': run})
        self.assertFalse(report['valid'])
        self.assertEqual(['issue-journal'], [issue['code'] for issue in report['issues']])

    def test_balance_conserves_faces_as_preparation_and_issues_advance(self):
        run = self.ref()
        before = self.lab.run('inventory-balance', {'run': run})
        self.assertEqual(4, before['original_faces'])
        self.assertEqual(4, before['in_storage'])
        self.assertEqual(0, before['staged_faces'])
        self.lab.run('stage', {'run': run, 'policy': 'split'})
        after = self.lab.run('inventory-balance', {'run': run})
        self.assertEqual(4, after['available_faces'])
        self.assertEqual(0, after['in_storage'])
        self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'tip', 'face': 'left'})
        final = self.lab.run('inventory-balance', {'run': run})
        self.assertEqual(4, final['staged_faces'])
        self.assertEqual(1, final['issued_faces'])
        self.assertEqual(3, final['available_faces'])
        self.assertEqual(0, final['restricted_faces'])

    def test_serial_balance_accounts_for_already_issued_and_unissued_units(self):
        run = self.ref()
        specimen = {'specimen': 'S3', 'left': {'backing': 'L1', 'width': 13, 'impression': 'I7'},
                    'right': {'backing': 'R3', 'width': 20, 'impression': 'I8'}}
        self.lab.run('load', {'run': run, 'specimens': [specimen]})
        self.lab.run('stage', {'run': run, 'policy': 'split'})
        self.lab.run('claim', {'run': run, 'request': 'q1', 'specimen': 'S1', 'reader': 'tip', 'face': 'left'})
        self.lab.run('hold', {'run': run, 'backing': 'L1', 'cause': 'adhesion'})
        rows = self.lab.run('backing-balance', {'run': run})['backings']
        line = next(row for row in rows if row['backing'] == 'L1')
        self.assertEqual({'backing': 'L1', 'supplied': 2, 'ready': 0, 'issued': 1, 'held': 1}, line)
        self.assertTrue(self.lab.run('verify', {'run': run})['valid'])
