from dataclasses import dataclass

from ..errors import invalid
from ..ledger import fields, key, number

FACES = ('left', 'right')
POLICIES = ('intact', 'split')


@dataclass(frozen=True)
class Face:
    name: str
    backing: str
    width: int
    impression: str

    @classmethod
    def parse(cls, face, data):
        fields(data, ('backing', 'width', 'impression'))
        return cls(face, key(data['backing'], 'backing'), number(data['width'], 'width', 1, 100),
                   key(data['impression'], 'impression'))

    def view(self):
        return {'face': self.name, 'backing': self.backing, 'width': self.width, 'impression': self.impression}


@dataclass(frozen=True)
class Specimen:
    name: str
    faces: tuple

    @classmethod
    def parse(cls, data):
        fields(data, ('specimen', *FACES))
        return cls(key(data['specimen'], 'specimen'), tuple(Face.parse(face, data[face]) for face in FACES))

    def view(self):
        return {'specimen': self.name, 'faces': [item.view() for item in self.faces]}


@dataclass(frozen=True)
class Package:
    specimen: str
    part: str
    faces: tuple

    @property
    def width(self):
        return sum(item.width for item in self.faces)

    def view(self):
        return {'specimen': self.specimen, 'part': self.part, 'width': self.width,
                'faces': [item.view() for item in self.faces]}


def loading(body):
    fields(body, ('run', 'specimens'))
    if not isinstance(body['specimens'], list) or not 1 <= len(body['specimens']) <= 48:
        raise invalid('load one to 48 specimens at a time')
    return key(body['run'], 'run'), [Specimen.parse(data) for data in body['specimens']]


def dressing(body):
    fields(body, ('run', 'policy'))
    if body['policy'] not in POLICIES:
        raise invalid('policy must be intact or split')
    return key(body['run'], 'run'), body['policy']
