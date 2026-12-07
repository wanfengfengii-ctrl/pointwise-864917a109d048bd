import json

from program.alternates import AlternatesGroup
from program.segments import make_segment
from program.sources import Source, SourceKind
from program.timeline import FrozenProgram, compile_timeline
from radio_contract import RadioError, require_id


class ProgramCatalog:
    def __init__(self, connection):
        self.connection = connection

    def initialize(self):
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS programs (
                program_id TEXT PRIMARY KEY,
                content TEXT NOT NULL
            )
        ''')
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS program_alternates (
                program_id TEXT PRIMARY KEY REFERENCES programs(program_id),
                alternates TEXT
            )
        ''')

    def insert_frozen(self, program):
        segments = [
            {
                'source_id': segment.source.source_id,
                'kind': segment.source.kind,
                'start': segment.start,
                'end': segment.end,
                'samples': segment.samples,
            }
            for segment in program.timeline.segments
        ]
        content = json.dumps(segments, separators=(',', ':'))
        cursor = self.connection.execute('''
            INSERT INTO programs (program_id, content) VALUES (?, ?)
            ON CONFLICT (program_id) DO NOTHING
        ''', (program.program_id, content))
        if cursor.rowcount == 0 and self._content(program.program_id) != content:
            raise RadioError(409, 'program_conflict', 'the original program is already frozen')
        alternates = None
        if program.alternates is not None:
            alternates = json.dumps(program.alternates.render(), separators=(',', ':'))
        cursor = self.connection.execute('''
            INSERT INTO program_alternates (program_id, alternates) VALUES (?, ?)
            ON CONFLICT (program_id) DO NOTHING
        ''', (program.program_id, alternates))
        if cursor.rowcount == 0 and self._alternates(program.program_id) != alternates:
            raise RadioError(409, 'program_conflict', 'the original program is already frozen')
        return program.program_id

    def _content(self, program_id):
        row = self.connection.execute(
            'SELECT content FROM programs WHERE program_id = ?', (program_id,)
        ).fetchone()
        return row['content'] if row is not None else None

    def _alternates(self, program_id):
        row = self.connection.execute(
            'SELECT alternates FROM program_alternates WHERE program_id = ?', (program_id,)
        ).fetchone()
        return row['alternates'] if row is not None else None

    def get_frozen(self, program_id):
        require_id(program_id, 'program_id')
        content = self._content(program_id)
        if content is None:
            raise RadioError(404, 'program_not_found')
        segments = []
        for item in json.loads(content):
            source = Source(item['source_id'], SourceKind(item['kind']))
            segments.append(make_segment(source, item['start'], item['end'], item['samples']))
        group = None
        encoded = self._alternates(program_id)
        if encoded is not None:
            data = json.loads(encoded)
            group = AlternatesGroup(data['source_ids'][0], data['source_ids'][1], data['common_id'])
        return FrozenProgram(program_id, compile_timeline(segments), group)
