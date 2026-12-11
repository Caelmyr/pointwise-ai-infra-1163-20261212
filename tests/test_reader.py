from foilpulse.errors import Refusal

from tests.support import LabCase


class TestReader(LabCase):
    def test_reader_shapes_are_distinct(self):
        run = self.issue_setup('intact')
        self.assertTrue(self.lab.run('aperture', {'run': run, 'specimen': 'S1', 'face': 'left', 'reader': 'seam'})['readers'][0]['fits'])
        self.assertFalse(self.lab.run('aperture', {'run': run, 'specimen': 'S1', 'face': 'left', 'reader': 'tip'})['readers'][0]['fits'])

    def test_hold_is_idempotent(self):
        run = self.issue_setup('intact')
        item = {'run': run, 'backing': 'R2', 'cause': 'adhesion'}
        self.assertEqual(self.lab.run('hold', item), self.lab.run('hold', item))

    def test_hold_conflict_is_rejected(self):
        run = self.issue_setup('intact')
        self.lab.run('hold', {'run': run, 'backing': 'R2', 'cause': 'adhesion'})
        with self.assertRaises(Refusal):
            self.lab.run('hold', {'run': run, 'backing': 'R2', 'cause': 'other'})

    def test_backing_status_lists_face(self):
        run = self.issue_setup('split')
        row = self.lab.run('backing-status', {'run': run, 'backing': 'R2'})
        self.assertEqual([{'face': 'right', 'specimen': 'S2'}], row['faces'])

    def test_aperture_reports_width(self):
        run = self.issue_setup('split')
        row = self.lab.run('aperture', {'run': run, 'specimen': 'S2', 'face': 'left', 'reader': 'tip'})
        self.assertEqual(5, row['readers'][0]['free_width'])

    def test_aperture_rejects_narrow_width_even_when_shape_fits(self):
        run = self.issue_setup('split')
        config = {'run': run, 'reader': 'narrow', 'mode': 'tip', 'limit': 21}
        self.assertEqual(self.lab.run('mount', config), self.lab.run('mount', config))
        with self.assertRaisesRegex(Refusal, 'already fixed'):
            self.lab.run('mount', config | {'limit': 25})
        args = {'run': run, 'specimen': 'S1', 'reader': 'narrow'}
        left = self.lab.run('aperture', args | {'face': 'left'})['readers'][0]
        right = self.lab.run('aperture', args | {'face': 'right'})['readers'][0]
        self.assertTrue(left['fits'])
        self.assertEqual(1, left['free_width'])
        self.assertFalse(right['fits'])
        self.assertEqual('reader-width', right['error'])

    def test_one_backing_serial_can_label_several_faces(self):
        run = self.ref()
        specimen = {'specimen': 'S3', 'left': {'backing': 'L1', 'width': 10, 'impression': 'A'},
                    'right': {'backing': 'R2', 'width': 15, 'impression': 'B'}}
        self.lab.run('load', {'run': run, 'specimens': [specimen]})
        self.lab.run('hold', {'run': run, 'backing': 'L1', 'cause': 'surface peeling'})
        covered = self.lab.run('backing-status', {'run': run, 'backing': 'L1'})
        self.assertEqual(['S1', 'S3'], [item['specimen'] for item in covered['faces']])
        self.assertEqual(2, self.lab.run('hold-register', {'run': run})['covered_faces'])
        self.assertEqual('surface peeling', covered['hold']['cause'])
