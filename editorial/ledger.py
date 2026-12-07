import json
from dataclasses import dataclass

from editorial.requests import WithdrawalRequest, WithdrawalStatus
from radio_contract import RadioError


@dataclass(frozen=True)
class WithdrawalRecord:
    request: WithdrawalRequest
    status: WithdrawalStatus
    receipt: dict | None


class WithdrawalLedger:
    def __init__(self, connection):
        self.connection = connection

    def initialize(self):
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS withdrawals (
                request_id TEXT PRIMARY KEY,
                program_id TEXT NOT NULL REFERENCES programs(program_id),
                target TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('pending', 'success', 'rejected')),
                receipt TEXT,
                CHECK ((status = 'pending') = (receipt IS NULL))
            )
        ''')
        self.connection.execute('''
            CREATE UNIQUE INDEX IF NOT EXISTS one_pending_withdrawal_per_program
            ON withdrawals (program_id) WHERE status = 'pending'
        ''')
        self.connection.execute('''
            CREATE INDEX IF NOT EXISTS withdrawal_program_requests
            ON withdrawals (program_id, request_id)
        ''')

    @staticmethod
    def _decode(row):
        request = WithdrawalRequest(row['program_id'], row['request_id'], row['target'])
        receipt = json.loads(row['receipt']) if row['receipt'] is not None else None
        return WithdrawalRecord(request, WithdrawalStatus(row['status']), receipt)

    def find_request(self, request_id):
        row = self.connection.execute('SELECT * FROM withdrawals WHERE request_id = ?', (request_id,)).fetchone()
        return self._decode(row) if row is not None else None

    def register_pending(self, request):
        pending = self.connection.execute('''
            SELECT request_id FROM withdrawals WHERE program_id = ? AND status = 'pending'
        ''', (request.program_id,)).fetchone()
        if pending is not None:
            raise RadioError(409, 'withdrawal_in_progress', 'the program already has a pending withdrawal')
        self.connection.execute('''
            INSERT INTO withdrawals (request_id, program_id, target, status)
            VALUES (?, ?, ?, 'pending')
        ''', (request.request_id, request.program_id, request.target))
        return WithdrawalRecord(request, WithdrawalStatus.PENDING, None)

    def settle(self, request, status, receipt):
        if status not in (WithdrawalStatus.SUCCESS, WithdrawalStatus.REJECTED):
            raise ValueError('settlement needs a terminal status')
        cursor = self.connection.execute('''
            UPDATE withdrawals SET status = ?, receipt = ?
            WHERE request_id = ? AND program_id = ? AND target = ? AND status = 'pending'
        ''', (status, json.dumps(receipt, separators=(',', ':')), request.request_id,
              request.program_id, request.target))
        if cursor.rowcount != 1:
            raise RuntimeError('settlement requires the bound pending request')
        return self.find_request(request.request_id)

    def list_for_program(self, program_id):
        rows = self.connection.execute('''
            SELECT * FROM withdrawals WHERE program_id = ? ORDER BY request_id
        ''', (program_id,))
        return tuple(self._decode(row) for row in rows)
