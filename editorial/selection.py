import json
from dataclasses import dataclass

from program.catalog import ProgramCatalog
from radio_contract import RadioError, require_id


# The station publishes one handling policy for divergent beats: 'editor'
# holds the beat with HTTP 202 until the editor designates a script, while
# 'on_air' would bind the priority candidate to the first actual broadcast.
ALTERNATES_POLICY = 'editor'


@dataclass(frozen=True)
class Selection:
    program_id: str
    source_id: str
    basis: dict
    request_id: str | None = None

    def render(self):
        return {'source_id': self.source_id, 'basis': self.basis}


class SelectionStore:
    def __init__(self, connection):
        self.connection = connection

    def initialize(self):
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS selections (
                program_id TEXT PRIMARY KEY REFERENCES programs(program_id),
                source_id TEXT NOT NULL,
                basis TEXT NOT NULL,
                request_id TEXT
            )
        ''')
        self.connection.execute('''
            CREATE UNIQUE INDEX IF NOT EXISTS one_editor_request_per_selection
            ON selections (request_id) WHERE request_id IS NOT NULL
        ''')

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        return Selection(row['program_id'], row['source_id'], json.loads(row['basis']), row['request_id'])

    def find(self, program_id):
        row = self.connection.execute(
            'SELECT * FROM selections WHERE program_id = ?', (program_id,)
        ).fetchone()
        return self._decode(row)

    def find_request(self, request_id):
        row = self.connection.execute(
            'SELECT * FROM selections WHERE request_id = ?', (request_id,)
        ).fetchone()
        return self._decode(row)

    def save(self, selection):
        basis = json.dumps(selection.basis, separators=(',', ':'))
        self.connection.execute('''
            INSERT INTO selections (program_id, source_id, basis, request_id) VALUES (?, ?, ?, ?)
        ''', (selection.program_id, selection.source_id, basis, selection.request_id))
        return selection


def select(connection, *, program_id, request_id, source_id):
    require_id(program_id, 'program_id')
    require_id(request_id, 'request_id')
    require_id(source_id, 'source_id')
    program = ProgramCatalog(connection).get_frozen(program_id)
    group = program.alternates
    if group is None:
        raise RadioError(409, 'no_candidate_group', 'this program has no candidate pair')
    if source_id not in group.source_ids:
        known = any(source.source_id == source_id for source in program.timeline.sources)
        if known:
            raise RadioError(409, 'not_a_candidate', f'{source_id} is not a candidate in this program')
        raise RadioError(404, 'source_not_found', f'{source_id} is not a source in this program')
    store = SelectionStore(connection)
    existing = store.find(program_id)
    if existing is not None:
        if existing.request_id == request_id and existing.source_id == source_id:
            return existing.render()
        raise RadioError(409, 'selection_conflict', 'the dedicated script is already chosen')
    if store.find_request(request_id) is not None:
        raise RadioError(409, 'request_conflict', 'this select number belongs to another request')
    selection = Selection(program_id, source_id, {'type': 'editor', 'request_id': request_id}, request_id)
    return store.save(selection).render()
