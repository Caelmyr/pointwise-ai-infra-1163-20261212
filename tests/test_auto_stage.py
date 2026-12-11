from foilpulse.errors import Refusal

from tests.support import LabCase


CHECK_DOCKET_1 = [(2, 6, 2, 1), (6, 2, 1, 0)]
CHECK_DOCKET_2 = [(2, 6, 2, 0), (6, 2, 1, 1)]


def rounds_payload(spec):
    return {'rounds': [{'round': f'r{i + 1}', 'fixture': 'rack', 'witness_slots': w,
                        'control_slots': c, 'witness_marks': wm, 'control_marks': cm}
                       for i, (w, c, wm, cm) in enumerate(spec)]}


def specimen(specimen_id, left_backing, right_backing):
    return {'specimen': specimen_id,
            'left': {'backing': left_backing, 'width': 10, 'impression': 'IL-' + specimen_id},
            'right': {'backing': right_backing, 'width': 12, 'impression': 'IR-' + specimen_id}}


class TestAutoRelease(LabCase):
    def prepare(self, run, spec, alpha=(1, 10), sealed=True, stock=True):
        self.lab.run('register', {'run': run, 'label': 'evidence docket', 'alpha': list(alpha)})
        self.lab.run('observe', {'run': run, **rounds_payload(spec)})
        if sealed:
            self.lab.run('seal', {'run': run})
        if stock:
            self.lab.run('load', {'run': run, 'specimens': [specimen('S1', 'L1', 'R1')]})

    def test_check_dockets_match_the_specification_fractions(self):
        self.prepare('one', CHECK_DOCKET_1)
        first = self.lab.run('assess', {'run': 'one'})['evidence_test']
        self.assertEqual([9, 112], first['tail_probability'])
        self.assertEqual('9/112', first['tail_fraction'])
        self.assertEqual('allowed', first['auto_release'])
        self.assertEqual(3, first['observed_witness_marks'])

        self.prepare('two', CHECK_DOCKET_2)
        second = self.lab.run('assess', {'run': 'two'})['evidence_test']
        self.assertEqual([207, 784], second['tail_probability'])
        self.assertEqual('denied', second['auto_release'])
        self.assertEqual('tail-above-alpha', second['reason'])

    def test_assess_keeps_the_legacy_summary_information(self):
        self.prepare('one', CHECK_DOCKET_1)
        view = self.lab.run('assess', {'run': 'one'})
        self.assertIn('pooled', view)
        self.assertIn('fixtures', view)
        self.assertIn('signal', view)
        self.assertIn('clearance', view)
        self.assertEqual(8, view['pooled']['witness_slots'])
        self.assertEqual(3, view['pooled']['witness_marks'])
        self.assertEqual(1, view['pooled']['control_marks'])
        self.assertIn('rack', view['fixtures'])

    def test_unsealed_docket_cannot_auto_release(self):
        self.prepare('open', CHECK_DOCKET_1, sealed=False)
        evidence = self.lab.run('assess', {'run': 'open'})['evidence_test']
        self.assertFalse(evidence['sealed'])
        self.assertEqual('denied', evidence['auto_release'])
        self.assertEqual('unsealed', evidence['reason'])
        with self.assertRaises(Refusal) as caught:
            self.lab.run('auto-stage', {'run': 'open'})
        self.assertEqual('unsealed', caught.exception.code)

    def test_zero_mark_rounds_are_legal_observations(self):
        self.lab.run('register', {'run': 'quiet', 'label': 'no marks'})
        self.lab.run('observe', {'run': 'quiet', 'rounds': [
            {'round': 'r1', 'fixture': 'f', 'witness_slots': 4, 'control_slots': 4,
             'witness_marks': 0, 'control_marks': 0}]})
        self.lab.run('seal', {'run': 'quiet'})
        evidence = self.lab.run('assess', {'run': 'quiet'})['evidence_test']
        self.assertEqual([1, 1], evidence['tail_probability'])
        self.assertEqual('denied', evidence['auto_release'])

    def test_alpha_boundary_is_inclusive(self):
        self.prepare('edge', [(1, 9, 1, 0)], alpha=(1, 10))
        evidence = self.lab.run('assess', {'run': 'edge'})['evidence_test']
        self.assertEqual([1, 10], evidence['tail_probability'])
        self.assertEqual('allowed', evidence['auto_release'])

    def test_denied_statistical_docket_cannot_auto_stage(self):
        self.prepare('two', CHECK_DOCKET_2)
        with self.assertRaises(Refusal) as caught:
            self.lab.run('auto-stage', {'run': 'two'})
        self.assertEqual('auto-release-denied', caught.exception.code)
        self.assertIsNone(self.lab.run('pieces', {'run': 'two'})['stage'])

    def test_auto_stage_requires_stock(self):
        self.prepare('empty', CHECK_DOCKET_1, stock=False)
        with self.assertRaises(Refusal) as caught:
            self.lab.run('auto-stage', {'run': 'empty'})
        self.assertEqual('no-stock', caught.exception.code)


class TestAutoStage(LabCase):
    def prepare(self, run='case', spec=CHECK_DOCKET_1):
        self.lab.run('register', {'run': run, 'label': 'automatic line', 'alpha': [1, 10]})
        self.lab.run('observe', {'run': run, **rounds_payload(spec)})
        self.lab.run('seal', {'run': run})
        self.lab.run('load', {'run': run, 'specimens': [
            specimen('S1', 'L1', 'R1'), specimen('S2', 'L2', 'R2')]})
        for reader, mode, limit in (('scan', 'scan', 60), ('tip', 'tip', 11), ('seam', 'seam', 60)):
            self.lab.run('mount', {'run': run, 'reader': reader, 'mode': mode, 'limit': limit})
        return run

    def test_auto_stage_is_fixed_to_split_without_any_operator_option(self):
        run = self.prepare()
        result = self.lab.run('auto-stage', {'run': run})
        stage = result['stage']
        self.assertEqual('split', stage['policy'])
        self.assertEqual('auto', stage['basis'])
        self.assertEqual([9, 112], stage['tail_probability'])
        self.assertEqual(self.lab.run('seal', {'run': run})['digest'], stage['digest'])
        packages = self.lab.run('pieces', {'run': run})['packages']
        self.assertEqual(4, len(packages))
        self.assertTrue(all(len(package['faces']) == 1 for package in packages))

    def test_auto_stage_is_idempotent_and_records_its_basis(self):
        run = self.prepare()
        first = self.lab.run('auto-stage', {'run': run})
        second = self.lab.run('auto-stage', {'run': run})
        self.assertEqual(first, second)
        entries = self.lab.run('events', {'run': run, 'operations': ['auto-stage']})['entries']
        self.assertEqual(1, len(entries))
        details = entries[0]['details']
        self.assertEqual({'policy': 'split', 'basis': 'auto', 'digest': first['stage']['digest'],
                          'tail_probability': [9, 112], 'alpha': [1, 10]}, details)
        self.assertTrue(self.lab.run('verify', {'run': run})['valid'])

    def test_manual_signoff_flow_remains_available_alongside_auto_stage(self):
        run = self.ref('manual')
        self.lab.run('stage', {'run': run, 'policy': 'intact'})
        stage = self.lab.run('pieces', {'run': run})['stage']
        self.assertEqual('manual', stage['basis'])
        self.assertIsNone(stage['tail_probability'])
        self.assertTrue(self.lab.run('verify', {'run': run})['valid'])

    def test_manual_preparation_blocks_later_automatic_preparation(self):
        run = self.ref('manual-first')
        self.lab.run('stage', {'run': run, 'policy': 'intact'})
        with self.assertRaises(Refusal) as caught:
            self.lab.run('auto-stage', {'run': run})
        self.assertEqual('prepared', caught.exception.code)

    def test_split_packages_cannot_serve_the_continuous_seam_reader(self):
        run = self.prepare()
        self.lab.run('auto-stage', {'run': run})
        with self.assertRaises(Refusal) as caught:
            self.lab.run('claim', {'run': run, 'request': 'seam-ticket', 'specimen': 'S1',
                                   'reader': 'seam', 'face': 'left'})
        self.assertEqual('reader-shape', caught.exception.code)
        # The narrow tip reader still receives one clean single-face article.
        tip = self.lab.run('claim', {'run': run, 'request': 'tip-ticket', 'specimen': 'S1',
                                     'reader': 'tip', 'face': 'left'})['receipt']
        self.assertEqual(['L1'], [face['backing'] for face in tip['package']['faces']])
        self.assertEqual(['left'], tip['showing'])

    def test_supported_readers_actual_issues_and_unavailable_service(self):
        run = self.prepare()
        self.lab.run('auto-stage', {'run': run})
        aperture = self.lab.run('aperture', {'run': run, 'specimen': 'S2', 'face': 'left'})['readers']
        fit = {row['reader']: row['fits'] for row in aperture}
        self.assertEqual({'scan': True, 'tip': True, 'seam': False}, fit)
        self.lab.run('claim', {'run': run, 'request': 'q-left', 'specimen': 'S2',
                                'reader': 'scan', 'face': 'left'})
        manifest = self.lab.run('shipping-manifest', {'run': run})['labels']
        self.assertEqual(['S2-left'], [f"{row['specimen']}-{row['part']}" for row in manifest])
        # After issuing one split face the other face still exists, but the seam
        # service for that original can never be supplied from split pieces.
        with self.assertRaises(Refusal) as caught:
            self.lab.run('claim', {'run': run, 'request': 'q-seam', 'specimen': 'S2',
                                   'reader': 'seam', 'face': 'right'})
        self.assertEqual('reader-shape', caught.exception.code)
