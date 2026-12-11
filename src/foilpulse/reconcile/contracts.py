from dataclasses import dataclass

from ..ledger import fields, key


@dataclass(frozen=True)
class Issue:
    request: str
    code: str
    detail: str

    def view(self):
        return {'request': self.request, 'code': self.code, 'detail': self.detail}


def case(body):
    fields(body, ('run',), ('specimen',))
    return key(body['run'], 'run'), key(body['specimen'], 'specimen') if 'specimen' in body else None


def package_key(package):
    return package['specimen'], package['part']


def request_name(receipt):
    return receipt['order']['request']
