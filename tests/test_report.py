from foilpulse.errors import Refusal

from tests.support import LabCase


class TestReport(LabCase):
    def test_pooled_report_exposes_counts(self):
        run = self.ref()
        report = self.lab.run('assess', {'run': run})
        self.assertEqual(12, report['pooled']['witness_slots'])
        self.assertEqual('witness-higher', report['signal'])

    def test_fixture_report_is_separate(self):
        run = self.ref()
        self.assertEqual(3, len(self.lab.run('comparison-table', {'run': run})['rows']))

    def test_rates_table_is_explicit(self):
        run = self.ref()
        table = self.lab.run('comparison-table', {'run': run, 'format': 'rates', 'fixture': 'fixture-a'})
        self.assertEqual(['fixture', 'witness_rate', 'control_rate', 'rate_gap'], table['columns'])

    def test_approval_requires_seal(self):
        self.lab.run('register', {'run': 'x', 'label': 'label'})
        with self.assertRaises(Refusal):
            self.lab.run('approve', {'run': 'x', 'digest': '0' * 64, 'reviewer': 'r', 'note': 'n'})

    def test_release_sheet_reports_signed(self):
        run = self.ref()
        self.assertEqual('signed', self.lab.run('release-sheet', {'run': run})['custody'])

    def test_empty_record_keeps_rates_undefined(self):
        self.lab.run('register', {'run': 'blank', 'label': 'empty'})
        assessed = self.lab.run('assess', {'run': 'blank'})
        self.assertEqual('empty', assessed['signal'])
        self.assertEqual({}, assessed['fixtures'])
        self.assertEqual(0, assessed['pooled']['witness_slots'])
        self.assertIsNone(assessed['pooled']['witness_rate'])
        self.assertIsNone(assessed['pooled']['control_rate'])
        self.assertIsNone(assessed['pooled']['rate_gap'])
        table = self.lab.run('comparison-table', {'run': 'blank', 'format': 'rates'})
        self.assertEqual([[None, None, None, None]], table['rows'])

    def test_zero_marks_have_defined_zero_rates_and_no_elevation(self):
        self.lab.run('register', {'run': 'blank', 'label': 'no marks'})
        self.lab.run('observe', {'run': 'blank', 'rounds': [{'round': 'r', 'fixture': 'f',
                     'witness_slots': 17, 'control_slots': 19, 'witness_marks': 0, 'control_marks': 0}]})
        assessed = self.lab.run('assess', {'run': 'blank'})
        self.assertEqual('level', assessed['signal'])
        self.assertEqual([0, 1], assessed['pooled']['witness_rate'])
        self.assertEqual([0, 1], assessed['pooled']['control_rate'])
        self.assertEqual([0, 1], assessed['fixtures']['f']['rate_gap'])

    def test_clearance_is_bound_to_the_frozen_seal(self):
        run = self.ref()
        status = self.lab.run('release', {'run': run})
        bad = {'run': run, 'digest': '0' * 64, 'reviewer': 'reviewer', 'note': 'wrong record'}
        with self.assertRaisesRegex(Refusal, 'does not match'):
            self.lab.run('approve', bad)
        proof = status['clearance']
        replay = self.lab.run('approve', {'run': run, 'digest': proof['digest'], 'reviewer': proof['reviewer'],
                                          'note': proof['note']})
        self.assertEqual(proof, replay['clearance'])
        with self.assertRaisesRegex(Refusal, 'immutable'):
            self.lab.run('approve', bad | {'digest': proof['digest']})
        self.assertEqual(status, self.lab.run('release', {'run': run}))

    def test_clearance_comparison_requires_existing_evidence(self):
        first = self.ref('first')
        second = self.ref('second')
        self.lab.run('register', {'run': 'old', 'label': 'manual log'})
        comparison = self.lab.run('review-comparison', {'run': first, 'other': second})
        self.assertTrue(comparison['same_evidence'])
        self.assertEqual('reviewer', comparison['shared_reviewer'])
        self.assertEqual('signed', comparison['run_phase'])
        old = self.lab.run('review-comparison', {'run': second, 'other': 'old'})
        self.assertEqual('awaiting-seal', old['other_phase'])
        self.assertFalse(old['same_evidence'])
        self.assertIsNone(old['shared_reviewer'])
