"""Exact witness-bias probability for sealed exposure dockets.

Within one exposure round, ``witness_slots + control_slots`` positions are
eligible and the round carries a fixed total number of marks. With no witness
preference every equally sized set of positions is equally likely, so the
number of marks landing on witness positions follows a hypergeometric
distribution. Rounds are independent, therefore the round distributions are
convolved to obtain the exact distribution of the pooled witness mark count.

All arithmetic stays exact. Round distributions are kept as integer counts
over a per-round denominator and combined with integer convolution; a single
:class:`~fractions.Fraction` is reduced when a tail probability is reported.
"""

from fractions import Fraction
from math import comb


def round_counts(witness_slots, control_slots, marks):
    """Return (witness-mark counts, denominator) for one round.

    The denominator is the number of ways the round's marks can occupy the
    eligible positions. Each key maps to the number of placements that put
    exactly that many marks on witness positions.
    """
    low = max(0, marks - control_slots)
    high = min(witness_slots, marks)
    denominator = comb(witness_slots + control_slots, marks)
    counts = {k: comb(witness_slots, k) * comb(control_slots, marks - k)
              for k in range(low, high + 1)}
    return counts, denominator


def convolve_counts(total, counts):
    """Convolve two integer placement-count distributions."""
    merged = {}
    for left_value, left_count in total.items():
        for right_value, right_count in counts.items():
            key = left_value + right_value
            merged[key] = merged.get(key, 0) + left_count * right_count
    return merged


def pooled_distribution(rounds):
    """Build the pooled integer-count distribution over witness marks.

    ``rounds`` is an iterable of objects exposing the four slot and mark
    counts. Returns the count dictionary, the joint denominator, the observed
    pooled witness mark count, and per-round checkable fractions.
    """
    totals = {0: 1}
    denominator = 1
    observed = 0
    per_round = []
    for row in rounds:
        marks = row.witness_marks + row.control_marks
        counts, round_denominator = round_counts(row.witness_slots, row.control_slots, marks)
        totals = convolve_counts(totals, counts)
        denominator *= round_denominator
        observed += row.witness_marks
        round_tail = sum((Fraction(count, round_denominator)
                          for value, count in counts.items() if value >= row.witness_marks), Fraction(0))
        per_round.append({
            'round': row.name,
            'witness_slots': row.witness_slots,
            'control_slots': row.control_slots,
            'witness_marks': row.witness_marks,
            'control_marks': row.control_marks,
            'marks': marks,
            'outcomes': round_denominator,
            'round_tail': [round_tail.numerator, round_tail.denominator],
        })
    return totals, denominator, observed, per_round


def tail_probability(rounds):
    """Exact probability that pooled witness marks reach the observed value."""
    totals, denominator, observed, per_round = pooled_distribution(rounds)
    if not per_round:
        return Fraction(1, 1), observed, per_round
    favorable = sum(count for value, count in totals.items() if value >= observed)
    return Fraction(favorable, denominator), observed, per_round
