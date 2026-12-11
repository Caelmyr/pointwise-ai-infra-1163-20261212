from dataclasses import dataclass

from ..errors import invalid
from ..ledger import fields, key, number


@dataclass(frozen=True)
class Round:
    name: str
    fixture: str
    witness_slots: int
    control_slots: int
    witness_marks: int
    control_marks: int

    @classmethod
    def parse(cls, data):
        fields(data, ('round', 'fixture', 'witness_slots', 'control_slots', 'witness_marks', 'control_marks'))
        a = number(data['witness_slots'], 'witness_slots', 1, 128)
        b = number(data['control_slots'], 'control_slots', 1, 128)
        return cls(key(data['round'], 'round'), key(data['fixture'], 'fixture'), a, b,
                   number(data['witness_marks'], 'witness_marks', 0, a),
                   number(data['control_marks'], 'control_marks', 0, b))

    def values(self):
        return self.name, self.fixture, self.witness_slots, self.control_slots, self.witness_marks, self.control_marks

    def view(self):
        return {'round': self.name, 'fixture': self.fixture, 'witness_slots': self.witness_slots,
                'control_slots': self.control_slots, 'witness_marks': self.witness_marks,
                'control_marks': self.control_marks}


def tray(body):
    fields(body, ('run', 'rounds'))
    records = body['rounds']
    if not isinstance(records, list) or not 1 <= len(records) <= 128:
        raise invalid('trays may carry between one and 128 rounds')
    return key(body['run'], 'run'), [Round.parse(record) for record in records]


@dataclass(frozen=True)
class RoundWindow:
    run: str
    fixture: str | None
    after: str
    limit: int

    @classmethod
    def parse(cls, body):
        fields(body, ('run',), ('fixture', 'after', 'limit'))
        name = key(body['run'], 'run')
        fixture = key(body['fixture'], 'fixture') if 'fixture' in body else None
        after = key(body['after'], 'after') if 'after' in body else ''
        limit = number(body.get('limit', 256), 'limit', 1, 256)
        return cls(name, fixture, after, limit)
