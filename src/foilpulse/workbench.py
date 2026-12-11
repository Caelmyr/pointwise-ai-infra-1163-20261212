from statistics import median
from time import perf_counter
import tracemalloc

from .errors import Refusal
from .routing import Lab


def demo_rounds():
    return [{'round': 'bench-' + str(n), 'fixture': 'rack-' + str(n % 2),
             'witness_slots': 8 + n, 'control_slots': 6 + n,
             'witness_marks': 2 + n % 4, 'control_marks': 1 + n % 3}
            for n in range(1, 9)]


def setup(lab, name, observations, split_at=0):
    lab.run('register', {'run': name, 'label': 'Reader commissioning'})
    if split_at:
        lab.run('observe', {'run': name, 'rounds': observations[:split_at]})
    lab.run('observe', {'run': name, 'rounds': observations[split_at:]})
    return lab.run('seal', {'run': name})['digest']


def demo(lab, name):
    ref = {'run': name}
    digest = setup(lab, name, demo_rounds())
    lab.run('approve', ref | {'digest': digest, 'reviewer': 'floor-review', 'note': 'Reader commissioning run'})
    lab.run('load', ref | {'specimens': [{'specimen': 'strip-A',
                                          'left': {'backing': 'bar-38', 'width': 18, 'impression': 'grain-A'},
                                          'right': {'backing': 'bar-39', 'width': 20, 'impression': 'grain-B'}}]})
    lab.run('mount', ref | {'reader': 'inspection', 'mode': 'scan', 'limit': 70})
    lab.run('stage', ref | {'policy': 'intact'})
    receipt = lab.run('claim', ref | {'request': 'training-ticket', 'reader': 'inspection',
                                      'specimen': 'strip-A', 'face': 'left'})
    return {'comparison': lab.run('assess', ref), **receipt, 'audit': lab.run('verify', ref),
            'traveler': lab.run('traveler', ref)}


def fault_replay(lab, name):
    ref = {'run': name}
    rounds = demo_rounds()
    digest = setup(lab, name, rounds)
    retry = lab.run('observe', ref | {'rounds': list(reversed(rounds))})
    try:
        lab.run('observe', ref | {'rounds': [rounds[0] | {'witness_marks': 1}]})
    except Refusal as exc:
        refusal = exc.code
    else:
        raise RuntimeError('conflicting evidence was accepted')
    return {'same_seal': digest == lab.run('seal', ref)['digest'], 'retry': retry,
            'conflict': refusal, 'rounds_retained': len(lab.run('observations', ref)['rounds'])}


def benchmark(count):
    rounds = demo_rounds()
    times = []
    tracemalloc.start()
    try:
        with Lab(':memory:') as lab:
            for turn in range(count):
                name = f'timing-{turn}'
                start = perf_counter()
                setup(lab, name, rounds, 3)
                result = lab.run('assess', {'run': name})
                if not result['pooled']['control_slots']:
                    raise RuntimeError('benchmark did not retain observations')
                times.append(perf_counter() - start)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return {'dockets': count, 'rounds_each': len(rounds), 'median_ms': round(median(times) * 1000, 3),
            'max_ms': round(max(times) * 1000, 3), 'peak_bytes': peak}
