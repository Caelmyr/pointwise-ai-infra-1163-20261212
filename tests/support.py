from pathlib import Path
import tempfile
import unittest

from foilpulse.routing import Lab


class LabCase(unittest.TestCase):
    on_disk = False

    def setUp(self):
        if not self.on_disk:
            self.lab = Lab(':memory:')
            self.addCleanup(self.lab.db.close)
            return
        self.temp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.temp.name) / 'witness.sqlite')
        self.addCleanup(self.temp.cleanup)
        self.lab = Lab(self.path)
        self.addCleanup(self.lab.db.close)

    def ref(self, run='case'):
        self.lab.run('register', {'run': run, 'label': 'paired film'})
        self.lab.run('observe', {'run': run, 'rounds': [
            {'round': 'r1', 'fixture': 'fixture-a', 'witness_slots': 5, 'control_slots': 4, 'witness_marks': 3, 'control_marks': 1},
            {'round': 'r2', 'fixture': 'fixture-b', 'witness_slots': 7, 'control_slots': 7, 'witness_marks': 3, 'control_marks': 1},
        ]})
        digest = self.lab.run('seal', {'run': run})['digest']
        self.lab.run('approve', {'run': run, 'digest': digest, 'reviewer': 'reviewer', 'note': 'accepted evidence'})
        self.lab.run('load', {'run': run, 'specimens': [
            {'specimen': 'S1', 'left': {'backing': 'L1', 'width': 20, 'impression': 'I1'}, 'right': {'backing': 'R1', 'width': 22, 'impression': 'I2'}},
            {'specimen': 'S2', 'left': {'backing': 'L2', 'width': 20, 'impression': 'I3'}, 'right': {'backing': 'R2', 'width': 22, 'impression': 'I4'}},
        ]})
        self.lab.run('mount', {'run': run, 'reader': 'scan', 'mode': 'scan', 'limit': 60})
        self.lab.run('mount', {'run': run, 'reader': 'seam', 'mode': 'seam', 'limit': 60})
        self.lab.run('mount', {'run': run, 'reader': 'tip', 'mode': 'tip', 'limit': 25})
        return run

    def issue_setup(self, policy='intact', run='case'):
        run = self.ref(run)
        self.lab.run('stage', {'run': run, 'policy': policy})
        return run
