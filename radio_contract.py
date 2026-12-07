OUTPUTS = ('main', 'hall')


class RadioError(Exception):
    def __init__(self, status, code, message=None):
        super().__init__(message or code)
        self.status = status
        self.code = code

    def body(self):
        return {'error': self.code, 'message': str(self)}


class AcceptedReply(Exception):
    """A business reply delivered with HTTP 202 instead of the usual 200."""

    def __init__(self, body):
        super().__init__(body)
        self.body = body


def require_id(value, field):
    if not isinstance(value, str) or not value.strip() or '\x00' in value:
        raise RadioError(400, 'invalid_id', f'{field} must be a nonempty identifier')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise RadioError(400, 'invalid_id', f'{field} must be valid Unicode') from exc
    return value


def require_int(value, field):
    if type(value) is not int:
        raise RadioError(400, 'invalid_integer', f'{field} must be an integer')
    return value


def require_output(value):
    if value not in OUTPUTS:
        raise RadioError(400, 'unknown_output', 'output must be main or hall')
    return value


def require_fields(value, required, optional=()):
    if not isinstance(value, dict):
        raise RadioError(400, 'invalid_object', 'expected a JSON object')
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    if missing or extra:
        raise RadioError(400, 'invalid_fields', f'missing={sorted(missing)}, extra={sorted(extra)}')
