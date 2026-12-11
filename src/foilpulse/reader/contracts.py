from dataclasses import dataclass

from ..errors import Refusal, invalid
from ..ledger import fields, key, number, text
from ..material.contracts import FACES

MODES = {'scan': (1, 2), 'tip': (1,), 'seam': (2,)}


@dataclass(frozen=True)
class Station:
    name: str
    mode: str
    limit: int

    @classmethod
    def parse(cls, body):
        fields(body, ('run', 'reader', 'mode', 'limit'))
        mode = body['mode']
        if not isinstance(mode, str) or mode not in MODES:
            raise invalid('mode must be scan, tip, or seam')
        return cls(key(body['reader'], 'reader'), mode, number(body['limit'], 'limit', 1, 200))

    def view(self):
        return {'reader': self.name, 'mode': self.mode, 'limit': self.limit}

    def inspect(self, package, requested):
        if len(package.faces) not in MODES[self.mode]:
            raise Refusal('reader-shape', f'{self.mode} cannot take a {package.part} package')
        if package.width > self.limit:
            raise Refusal('reader-width', f'{package.width} exceeds reader width {self.limit}')
        if self.mode == 'seam':
            return FACES
        return (requested,)


@dataclass(frozen=True)
class Hold:
    serial: str
    cause: str

    @classmethod
    def parse(cls, body):
        fields(body, ('run', 'backing', 'cause'))
        return cls(key(body['backing'], 'backing'), text(body['cause'], 'cause', 200))

    def view(self):
        return {'backing': self.serial, 'cause': self.cause}


@dataclass(frozen=True)
class ApertureCheck:
    run: str
    specimen: str
    face: str
    reader: str | None

    @classmethod
    def parse(cls, body):
        fields(body, ('run', 'specimen', 'face'), ('reader',))
        if body['face'] not in FACES:
            raise invalid('face must be left or right')
        reader = key(body['reader'], 'reader') if 'reader' in body else None
        return cls(key(body['run'], 'run'), key(body['specimen'], 'specimen'), body['face'], reader)
