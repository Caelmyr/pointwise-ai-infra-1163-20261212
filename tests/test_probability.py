from fractions import Fraction
from itertools import combinations, product
from math import comb
import unittest

from foilpulse.probability import convolve_counts, pooled_distribution, round_counts, tail_probability
from foilpulse.rounds.contracts import Round


def make_round(name, witness_slots, control_slots, witness_marks, control_marks):
    return Round(name, 'fixture', witness_slots, control_slots, witness_marks, control_marks)


# The two review dockets mandated by the specification, in
# (witness_slots, control_slots, witness_marks, control_marks) order.
CHECK_DOCKET_1 = [(2, 6, 2, 1), (6, 2, 1, 0)]
CHECK_DOCKET_2 = [(2, 6, 2, 0), (6, 2, 1, 1)]


def as_rounds(spec):
    return [make_round(f'r{i + 1}', *values) for i, values in enumerate(spec)]


def brute_force_tail(spec):
    """Independent enumeration over every per-round placement for cross-checking."""
    favorable = 0
    total = 0
    spaces = []
    observed = 0
    for witness_slots, control_slots, witness_marks, control_marks in spec:
        marks = witness_marks + control_marks
        observed += witness_marks
        slots = ['w'] * witness_slots + ['c'] * control_slots
        placements = list(combinations(range(len(slots)), marks))
        spaces.append((slots, placements))
    for choices in product(*(placements for _, placements in spaces)):
        witness_total = 0
        for (slots, _), chosen in zip(spaces, choices):
            witness_total += sum(1 for index in chosen if slots[index] == 'w')
        total += 1
        if witness_total >= observed:
            favorable += 1
    return Fraction(favorable, total)


class TestProbability(unittest.TestCase):
    def test_round_distribution_is_hypergeometric(self):
        counts, denominator = round_counts(2, 6, 3)
        self.assertEqual(comb(8, 3), denominator)
        self.assertEqual({0: comb(2, 0) * comb(6, 3), 1: comb(2, 1) * comb(6, 2),
                          2: comb(2, 2) * comb(6, 1)}, counts)
        self.assertEqual(denominator, sum(counts.values()))

    def test_zero_mark_round_is_a_point_mass(self):
        counts, denominator = round_counts(2, 6, 0)
        self.assertEqual(({0: 1}, 1), (counts, denominator))

    def test_convolution_adds_counts(self):
        self.assertEqual({0: 1, 1: 2, 2: 1}, convolve_counts({0: 1}, {0: 1, 1: 2, 2: 1}))

    def test_check_docket_one_tail_is_nine_over_one_hundred_twelve(self):
        probability, observed, per_round = tail_probability(as_rounds(CHECK_DOCKET_1))
        self.assertEqual(3, observed)
        self.assertEqual(Fraction(9, 112), probability)
        self.assertEqual([[3, 28], [3, 4]], [row['round_tail'] for row in per_round])
        self.assertEqual([56, 8], [row['outcomes'] for row in per_round])
        # Exact pooled fraction agrees with a fully independent enumeration.
        self.assertEqual(brute_force_tail(CHECK_DOCKET_1), probability)

    def test_check_docket_two_tail_fails_alpha(self):
        probability, observed, _ = tail_probability(as_rounds(CHECK_DOCKET_2))
        self.assertEqual(3, observed)
        self.assertEqual(Fraction(207, 784), probability)
        self.assertGreater(probability, Fraction(1, 10))
        self.assertEqual(brute_force_tail(CHECK_DOCKET_2), probability)

    def test_only_first_check_docket_qualifies_at_alpha_one_tenth(self):
        alpha = Fraction(1, 10)
        first, _, _ = tail_probability(as_rounds(CHECK_DOCKET_1))
        second, _, _ = tail_probability(as_rounds(CHECK_DOCKET_2))
        self.assertLessEqual(first, alpha)
        self.assertGreater(second, alpha)

    def test_tail_is_inclusive_at_the_alpha_boundary(self):
        probability, _, _ = tail_probability([make_round('r', 1, 9, 1, 0)])
        self.assertEqual(Fraction(1, 10), probability)

    def test_pooled_distribution_normalizes_to_the_joint_denominator(self):
        totals, denominator, observed, _ = pooled_distribution(as_rounds(CHECK_DOCKET_1))
        self.assertEqual(3, observed)
        self.assertEqual(56 * 8, denominator)
        self.assertEqual(denominator, sum(totals.values()))


if __name__ == '__main__':
    unittest.main()
