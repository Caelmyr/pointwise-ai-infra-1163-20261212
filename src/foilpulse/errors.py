class Refusal(Exception):
    def __init__(self, code, message, status=409):
        super().__init__(message)
        self.code = code
        self.status = status

    def payload(self):
        return {'error': self.code, 'message': str(self)}


def invalid(message):
    return Refusal('invalid', message, 400)


def missing(resource):
    return Refusal('missing', resource + ' was not found', 404)
