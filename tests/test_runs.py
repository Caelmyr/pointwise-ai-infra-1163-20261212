from foilpulse.errors import Refusal

from tests.support import LabCase


class TestRuns(LabCase):
    def test_registration_is_repeatable(self):
        first = self.lab.run('register', {'run': 'x', 'label': 'label'})
        self.assertEqual(first, self.lab.run('register', {'run': 'x', 'label': 'label'}))

    def test_registration_conflict_is_rejected(self):
        self.lab.run('register', {'run': 'x', 'label': 'label'})
        with self.assertRaisesRegex(Refusal, 'different registration'):
            self.lab.run('register', {'run': 'x', 'label': 'other'})

    def test_status_has_phase(self):
        self.lab.run('register', {'run': 'x', 'label': 'label'})
        self.assertEqual('collecting', self.lab.run('status', {'run': 'x'})['phase'])

    def test_directory_is_cursored(self):
        self.lab.run('register', {'run': 'b', 'label': 'label'})
        self.lab.run('register', {'run': 'a', 'label': 'label'})
        page = self.lab.run('directory', {'limit': 1})
        self.assertTrue(page['more'])
        self.assertEqual('a', page['dockets'][0]['run'])

    def test_activity_counts_journal(self):
        run = self.ref()
        self.assertGreaterEqual(self.lab.run('activity', {'run': run})['total'], 5)

    def test_journal_window_keeps_same_upper_bound_during_later_work(self):
        run = self.ref()
        first = self.lab.run('events', {'run': run, 'limit': 2})
        self.assertTrue(first['more'])
        self.lab.run('hold', {'run': run, 'backing': 'L1', 'cause': 'adhesion'})
        tail = self.lab.run('events', {'run': run, 'after': first['after'], 'through': first['through']})
        self.assertTrue(tail['entries'])
        self.assertEqual(first['through'], tail['through'])
        self.assertNotIn('hold', [row['operation'] for row in tail['entries']])
        current = self.lab.run('events', {'run': run, 'operations': ['hold']})
        self.assertEqual(['hold'], [row['operation'] for row in current['entries']])
        seq = current['entries'][0]['seq']
        result = self.lab.run('event', {'run': run, 'seq': seq})
        self.assertEqual('L1', result['details']['backing'])

    def test_seal_and_config_survive_canonical_alpha_retry(self):
        initial = self.lab.run('register', {'run': 'x', 'label': 'Label', 'alpha': [4, 20]})
        self.assertEqual([1, 5], initial['alpha'])
        row = {'round': 'r', 'fixture': 'f', 'witness_slots': 1, 'control_slots': 1,
               'witness_marks': 0, 'control_marks': 1}
        self.lab.run('observe', {'run': 'x', 'rounds': [row]})
        seal = self.lab.run('seal', {'run': 'x'})['digest']
        repeated = self.lab.run('register', {'run': 'x', 'label': 'Label', 'alpha': [1, 5]})
        self.assertEqual('sealed', repeated['phase'])
        self.assertEqual(seal, repeated['digest'])
        with self.assertRaises(Refusal):
            self.lab.run('register', {'run': 'x', 'label': 'Label', 'alpha': [1, 4]})
        self.assertEqual(seal, self.lab.run('status', {'run': 'x'})['digest'])

    def test_windows_and_direct_lookups_never_read_another_docket(self):
        name = self.ref()
        foreign = self.lab.run('register', {'run': 'foreign', 'label': 'other'})
        self.assertEqual('foreign', foreign['run'])
        outer = self.lab.run('events', {'run': 'foreign'})
        self.assertEqual(['register'], [item['operation'] for item in outer['entries']])
        seq = outer['entries'][0]['seq']
        with self.assertRaises(Refusal) as caught:
            self.lab.run('event', {'run': name, 'seq': seq})
        self.assertEqual('missing', caught.exception.code)
        result = self.lab.run('directory', {'after': 'case'})
        self.assertEqual(['foreign'], [record['run'] for record in result['dockets']])
