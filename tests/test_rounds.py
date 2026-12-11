from foilpulse.errors import Refusal

from tests.support import LabCase


class TestRounds(LabCase):
    def test_observations_are_replayed(self):
        self.lab.run('register', {'run': 'x', 'label': 'label'})
        row = {'round': 'r', 'fixture': 'f', 'witness_slots': 2, 'control_slots': 3, 'witness_marks': 1, 'control_marks': 0}
        self.assertEqual(1, self.lab.run('observe', {'run': 'x', 'rounds': [row]})['accepted'])
        self.assertEqual(0, self.lab.run('observe', {'run': 'x', 'rounds': [row]})['accepted'])

    def test_conflicting_round_is_atomic(self):
        self.lab.run('register', {'run': 'x', 'label': 'label'})
        row = {'round': 'r', 'fixture': 'f', 'witness_slots': 2, 'control_slots': 3, 'witness_marks': 1, 'control_marks': 0}
        self.lab.run('observe', {'run': 'x', 'rounds': [row]})
        with self.assertRaises(Refusal):
            self.lab.run('observe', {'run': 'x', 'rounds': [row | {'control_marks': 1}]})
        self.assertEqual(1, len(self.lab.run('observations', {'run': 'x'})['rounds']))

    def test_seal_is_stable(self):
        self.lab.run('register', {'run': 'x', 'label': 'label'})
        self.lab.run('observe', {'run': 'x', 'rounds': [{'round': 'r', 'fixture': 'f', 'witness_slots': 1, 'control_slots': 1, 'witness_marks': 0, 'control_marks': 0}]})
        self.assertEqual(self.lab.run('seal', {'run': 'x'}), self.lab.run('seal', {'run': 'x'}))

    def test_sealed_rounds_reject_new_data(self):
        self.lab.run('register', {'run': 'x', 'label': 'label'})
        self.lab.run('observe', {'run': 'x', 'rounds': [{'round': 'r', 'fixture': 'f', 'witness_slots': 1, 'control_slots': 1, 'witness_marks': 0, 'control_marks': 0}]})
        self.lab.run('seal', {'run': 'x'})
        with self.assertRaises(Refusal):
            self.lab.run('observe', {'run': 'x', 'rounds': [{'round': 's', 'fixture': 'f', 'witness_slots': 1, 'control_slots': 1, 'witness_marks': 1, 'control_marks': 0}]})

    def test_fixture_window_and_single_read(self):
        run = self.ref()
        self.assertEqual(2, len(self.lab.run('fixtures', {'run': run})['fixtures']))
        self.assertEqual('r1', self.lab.run('exposure', {'run': run, 'round': 'r1'})['round']['round'])

    def test_partition_and_order_leave_the_same_seal(self):
        rows = [{'round': f'frame-{n}', 'fixture': f'panel-{n % 2}', 'witness_slots': 5 + n,
                 'control_slots': 4, 'witness_marks': n, 'control_marks': n % 3} for n in range(5)]
        for name in ('single', 'chunks', 'reverse'):
            self.lab.run('register', {'run': name, 'label': 'partition checks'})
        self.lab.run('observe', {'run': 'single', 'rounds': rows})
        for chunk in (rows[3:], rows[:2], rows[2:3]):
            self.lab.run('observe', {'run': 'chunks', 'rounds': chunk})
        for row in reversed(rows):
            self.lab.run('observe', {'run': 'reverse', 'rounds': [row]})
        digests = {self.lab.run('seal', {'run': name})['digest'] for name in ('single', 'chunks', 'reverse')}
        self.assertEqual(1, len(digests))
        comparison = self.lab.run('compare-seals', {'run': 'single', 'other': 'reverse'})
        self.assertTrue(comparison['identical'])
        self.assertEqual([], comparison['changed'])
        for name in ('single', 'chunks', 'reverse'):
            result = self.lab.run('assess', {'run': name})
            self.assertEqual([2, 7], result['pooled']['witness_rate'])
            self.assertEqual([1, 5], result['pooled']['control_rate'])

    def test_bad_last_round_cannot_leak_an_earlier_valid_round(self):
        self.lab.run('register', {'run': 'x', 'label': 'Lab'})
        record = {'round': 'old', 'fixture': 'f', 'witness_slots': 2, 'control_slots': 2,
                  'witness_marks': 1, 'control_marks': 0}
        self.lab.run('observe', {'run': 'x', 'rounds': [record]})
        with self.assertRaisesRegex(Refusal, 'different measurements'):
            self.lab.run('observe', {'run': 'x', 'rounds': [record | {'round': 'new'}, record | {'control_marks': 2}]})
        seen = self.lab.run('observations', {'run': 'x'})['rounds']
        self.assertEqual([record], seen)
        activity = self.lab.run('activity', {'run': 'x'})
        self.assertEqual(2, activity['total'])

    def test_filtered_paging_keeps_fixture_and_canonical_order(self):
        rows = [{'round': round_id, 'fixture': fixture, 'witness_slots': 7,
                 'control_slots': 2, 'witness_marks': 2, 'control_marks': 1}
                for round_id, fixture in [('c', 'arm'), ('b', 'jig'), ('a', 'arm')]]
        self.lab.run('register', {'run': 'x', 'label': 'Lab'})
        self.lab.run('observe', {'run': 'x', 'rounds': rows})
        for cap in (1, 2):
            page = self.lab.run('observations', {'run': 'x', 'fixture': 'arm', 'limit': cap})
            self.assertEqual(['a', 'c'][:cap], [item['round'] for item in page['rounds']])
            tail = self.lab.run('observations', {'run': 'x', 'fixture': 'arm', 'after': page['after']})
            self.assertEqual(['a', 'c'][cap:], [item['round'] for item in tail['rounds']])
            self.assertEqual(cap == 1, page['more'])
            self.assertFalse(tail['more'])

    def test_seal_comparison_reports_omitted_and_changed_rounds(self):
        for name in ('day', 'night'):
            self.lab.run('register', {'run': name, 'label': 'lab'})
        base = {'round': 'same', 'fixture': 'arm', 'witness_slots': 5, 'control_slots': 4,
                'witness_marks': 2, 'control_marks': 1}
        self.lab.run('observe', {'run': 'day', 'rounds': [base, base | {'round': 'day-only'}]})
        self.lab.run('observe', {'run': 'night', 'rounds': [base | {'witness_marks': 1}, base | {'round': 'night-only'}]})
        for name in ('day', 'night'):
            self.lab.run('seal', {'run': name})
        result = self.lab.run('compare-seals', {'run': 'day', 'other': 'night'})
        self.assertFalse(result['identical'])
        self.assertEqual(['same'], result['changed'])
        self.assertEqual(['day-only'], result['only_run'])
        self.assertEqual(['night-only'], result['only_other'])
