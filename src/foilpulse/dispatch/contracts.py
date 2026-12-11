from dataclasses import dataclass

from ..errors import invalid
from ..ledger import fields, key, number
from ..material.contracts import FACES, Package
from ..reader.contracts import Station


@dataclass(frozen=True)
class Order:
    run: str
    request: str
    specimen: str
    reader: str
    face: str

    @classmethod
    def parse(cls, body):
        fields(body, ('run', 'request', 'specimen', 'reader', 'face'))
        if body['face'] not in FACES:
            raise invalid('face must be left or right')
        labels = ('run', 'request', 'specimen', 'reader')
        return cls(*(key(body[name], name) for name in labels), body['face'])

    def details(self):
        return {'run': self.run, 'request': self.request, 'specimen': self.specimen,
                'reader': self.reader, 'face': self.face}


@dataclass(frozen=True)
class Delivery:
    order: Order
    station: Station
    package: Package
    showing: tuple

    def view(self, seq):
        return {'order': self.order.details(), 'station': self.station.view(), 'package': self.package.view(),
                'showing': list(self.showing), 'seq': seq}


@dataclass(frozen=True)
class ReceiptQuery:
    run: str
    after: int
    limit: int
    specimen: str | None

    @classmethod
    def parse(cls, body):
        fields(body, ('run',), ('after', 'limit', 'specimen'))
        name = key(body['run'], 'run')
        after = number(body.get('after', 0), 'after', 0, 2**63 - 1)
        limit = number(body.get('limit', 100), 'limit', 1, 200)
        specimen = key(body['specimen'], 'specimen') if 'specimen' in body else None
        return cls(name, after, limit, specimen)


def shipping_label(payload):
    order = payload['order']
    package = payload['package']
    return {'request': order['request'], 'specimen': order['specimen'], 'reader': order['reader'],
            'part': package['part'], 'backings': [panel['backing'] for panel in package['faces']],
            'showing': payload['showing'], 'seq': payload['seq']}
