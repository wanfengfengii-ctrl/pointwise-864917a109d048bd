import json
from dataclasses import asdict, dataclass

from audition.contributions import Contribution
from program.sources import SourceKind


@dataclass(frozen=True)
class PlaybackEntry:
    output: str
    program_id: str
    beat: int
    mix: int
    contributions: tuple[Contribution, ...]


class PlaybackJournal:
    def __init__(self, connection):
        self.connection = connection

    def initialize(self):
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS playback_journal (
                output TEXT NOT NULL,
                program_id TEXT NOT NULL,
                beat TEXT NOT NULL,
                mix TEXT NOT NULL,
                contributions TEXT NOT NULL,
                PRIMARY KEY (output, program_id, beat),
                FOREIGN KEY (output, program_id) REFERENCES playback_positions(output, program_id)
            )
        ''')

    def append(self, entry):
        contributions = [asdict(item) for item in entry.contributions]
        self.connection.execute('''
            INSERT INTO playback_journal (output, program_id, beat, mix, contributions)
            VALUES (?, ?, ?, ?, ?)
        ''', (entry.output, entry.program_id, str(entry.beat), str(entry.mix),
              json.dumps(contributions, separators=(',', ':'))))

    @staticmethod
    def _decode(row):
        contributions = tuple(
            Contribution(item['source_id'], SourceKind(item['kind']), item['sample'])
            for item in json.loads(row['contributions'])
        )
        return PlaybackEntry(row['output'], row['program_id'], int(row['beat']), int(row['mix']), contributions)

    def get_beat(self, output, program_id, beat):
        row = self.connection.execute('''
            SELECT * FROM playback_journal WHERE output = ? AND program_id = ? AND beat = ?
        ''', (output, program_id, str(beat))).fetchone()
        return self._decode(row) if row is not None else None

    def read_prefix(self, output, program_id, through_beat=None):
        rows = self.connection.execute('''
            SELECT * FROM playback_journal WHERE output = ? AND program_id = ?
        ''', (output, program_id))
        entries = (
            self._decode(row) for row in rows
            if through_beat is None or int(row['beat']) <= through_beat
        )
        return tuple(sorted(entries, key=lambda entry: entry.beat))
