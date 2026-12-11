from dataclasses import dataclass
from fractions import Fraction

from ..errors import invalid
from ..ledger import fields, key, text


def pair(value):
    return [value.numerator, value.denominator] if value is not None else None


@dataclass(frozen=True)
class Totals:
    witness_slots: int = 0
    control_slots: int = 0
    witness_marks: int = 0
    control_marks: int = 0

    def including(self, row):
        return Totals(self.witness_slots + row.witness_slots, self.control_slots + row.control_slots,
                      self.witness_marks + row.witness_marks, self.control_marks + row.control_marks)

    def result(self):
        witness = Fraction(self.witness_marks, self.witness_slots) if self.witness_slots else None
        control = Fraction(self.control_marks, self.control_slots) if self.control_slots else None
        return {'witness_slots': self.witness_slots, 'control_slots': self.control_slots,
                'witness_marks': self.witness_marks, 'control_marks': self.control_marks,
                'witness_rate': pair(witness), 'control_rate': pair(control),
                'rate_gap': pair(witness - control) if witness is not None and control is not None else None}


@dataclass(frozen=True)
class Signoff:
    run: str
    digest: str
    reviewer: str
    note: str

    @classmethod
    def parse(cls, body):
        fields(body, ('run', 'digest', 'reviewer', 'note'))
        digest = body['digest']
        if not isinstance(digest, str) or len(digest) != 64 or any(ch not in '0123456789abcdef' for ch in digest):
            raise invalid('digest must be the hexadecimal seal value')
        return cls(key(body['run'], 'run'), digest, key(body['reviewer'], 'reviewer'), text(body['note'], 'note', 240))

    def details(self):
        return {'digest': self.digest, 'reviewer': self.reviewer, 'note': self.note}


@dataclass(frozen=True)
class Columns:
    view: str
    fixture: str | None

    @classmethod
    def parse(cls, body):
        fields(body, ('run',), ('fixture', 'format'))
        fmt = body.get('format', 'counts')
        if fmt not in ('counts', 'rates'):
            raise invalid('format must be counts or rates')
        return cls(fmt, key(body['fixture'], 'fixture') if 'fixture' in body else None)

    def selections(self):
        if self.view == 'counts':
            return ('witness_slots', 'control_slots', 'witness_marks', 'control_marks')
        return ('witness_rate', 'control_rate', 'rate_gap')
