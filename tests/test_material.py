from foilpulse.errors import Refusal

from tests.support import LabCase


class TestMaterial(LabCase):
    def test_intact_package_contains_both_faces(self):
        run = self.issue_setup('intact')
        packages = self.lab.run('pieces', {'run': run})['packages']
        self.assertEqual(2, len(packages[0]['faces']))

    def test_split_package_has_one_face(self):
        run = self.issue_setup('split')
        self.assertTrue(all(len(item['faces']) == 1 for item in self.lab.run('pieces', {'run': run})['packages']))

    def test_stage_policy_is_immutable(self):
        run = self.issue_setup('intact')
        with self.assertRaises(Refusal):
            self.lab.run('stage', {'run': run, 'policy': 'split'})

    def test_labels_include_backing_lineage(self):
        run = self.issue_setup('split')
        labels = self.lab.run('package-labels', {'run': run})['labels']
        self.assertEqual({'L1', 'R1', 'L2', 'R2'}, {row['backing_line'] for row in labels})

    def test_loading_after_stage_rejects_new_specimen(self):
        run = self.issue_setup('intact')
        with self.assertRaises(Refusal):
            self.lab.run('load', {'run': run, 'specimens': [{'specimen': 'S3', 'left': {'backing': 'L3', 'width': 1, 'impression': 'I'}, 'right': {'backing': 'R3', 'width': 1, 'impression': 'J'}}]})

    def test_load_conflict_preserves_all_existing_physical_details(self):
        run = self.ref()
        original = self.lab.run('pieces', {'run': run})
        left = {'backing': 'L3', 'width': 3, 'impression': 'X'}
        right = {'backing': 'R3', 'width': 4, 'impression': 'Y'}
        batch = [{'specimen': 'S3', 'left': left, 'right': right},
                 {'specimen': 'S1', 'left': left, 'right': right}]
        with self.assertRaisesRegex(Refusal, 'different physical record'):
            self.lab.run('load', {'run': run, 'specimens': batch})
        self.assertEqual(original, self.lab.run('pieces', {'run': run}))
        self.assertEqual(1, self.lab.run('load', {'run': run, 'specimens': batch[:1]})['accepted'])
        self.lab.run('stage', {'run': run, 'policy': 'intact'})
        labels = self.lab.run('package-labels', {'run': run})['labels']
        self.assertEqual('L3+R3', labels[2]['backing_line'])
        self.assertEqual(7, labels[2]['width'])
        self.assertEqual(1, self.lab.run('load', {'run': run, 'specimens': batch[:1]})['replayed'])

    def test_manual_signoff_and_physical_stock_open_different_gates(self):
        name = 'docket'
        self.lab.run('register', {'run': name, 'label': 'Audit'})
        args = {'run': name, 'policy': 'intact'}
        with self.assertRaisesRegex(Refusal, 'release the sealed docket'):
            self.lab.run('stage', args)
        item = {'round': 'r', 'fixture': 'f', 'witness_slots': 1, 'control_slots': 1,
                'witness_marks': 0, 'control_marks': 0}
        self.lab.run('observe', {'run': name, 'rounds': [item]})
        digest = self.lab.run('seal', {'run': name})['digest']
        self.lab.run('approve', {'run': name, 'digest': digest, 'reviewer': 'lead', 'note': 'checked'})
        with self.assertRaisesRegex(Refusal, 'no originals'):
            self.lab.run('stage', args)
        result = self.lab.run('pieces', {'run': name})
        self.assertEqual([], result['packages'])
        self.assertIsNone(result['stage'])

    def test_original_card_is_unchanged_by_split_preparation(self):
        run = self.ref()
        args = {'run': run, 'specimen': 'S2'}
        before = self.lab.run('specimen-card', args)
        self.assertEqual('S2', before['original']['specimen'])
        self.assertEqual([], before['packages'])
        self.lab.run('stage', {'run': run, 'policy': 'split'})
        after = self.lab.run('specimen-card', args)
        self.assertEqual(before['original'], after['original'])
        widths = {pack['part']: pack['width'] for pack in after['packages']}
        self.assertEqual({'left': 20, 'right': 22}, widths)
        self.assertEqual('split', after['stage']['policy'])
