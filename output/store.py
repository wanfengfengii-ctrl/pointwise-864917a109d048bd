from output.progress import PlaybackPosition


class PlaybackStore:
    def __init__(self, connection):
        self.connection = connection

    def initialize(self):
        # Beat positions are stored as decimal text to preserve Python integers.
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS playback_positions (
                output TEXT NOT NULL,
                program_id TEXT NOT NULL REFERENCES programs(program_id),
                next_beat TEXT,
                PRIMARY KEY (output, program_id)
            )
        ''')
        self.connection.execute('''
            CREATE UNIQUE INDEX IF NOT EXISTS one_active_program_per_output
            ON playback_positions (output) WHERE next_beat IS NOT NULL
        ''')

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        beat = int(row['next_beat']) if row['next_beat'] is not None else None
        return PlaybackPosition(row['output'], row['program_id'], beat)

    def get_active(self, output):
        row = self.connection.execute('''
            SELECT * FROM playback_positions WHERE output = ? AND next_beat IS NOT NULL
        ''', (output,)).fetchone()
        return self._decode(row)

    def get_progress(self, output, program_id):
        row = self.connection.execute('''
            SELECT * FROM playback_positions WHERE output = ? AND program_id = ?
        ''', (output, program_id)).fetchone()
        return self._decode(row)

    def attach(self, position):
        self.connection.execute('''
            INSERT INTO playback_positions (output, program_id, next_beat) VALUES (?, ?, ?)
        ''', (position.output, position.program_id, str(position.next_beat)))

    def save_progress(self, position):
        next_beat = str(position.next_beat) if position.next_beat is not None else None
        cursor = self.connection.execute('''
            UPDATE playback_positions SET next_beat = ?
            WHERE output = ? AND program_id = ? AND next_beat IS NOT NULL
        ''', (next_beat, position.output, position.program_id))
        if cursor.rowcount != 1:
            raise RuntimeError('playback position was not active at commit')
