import hashlib
import json
from dataclasses import asdict

from handover.reconcile import HandoverReport


class HandoverStore:
    def __init__(self, connection):
        self.connection = connection

    def initialize(self):
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS handovers (
                handover_id TEXT PRIMARY KEY,
                program_id TEXT NOT NULL REFERENCES programs(program_id),
                request_id TEXT NOT NULL,
                report TEXT NOT NULL,
                UNIQUE (program_id, request_id)
            )
        ''')

    def find_by_request(self, program_id, request_id):
        row = self.connection.execute('''
            SELECT report FROM handovers WHERE program_id = ? AND request_id = ?
        ''', (program_id, request_id)).fetchone()
        return json.loads(row['report']) if row is not None else None

    def save_issued(self, report: HandoverReport, request_id):
        key = json.dumps([report.program_id, request_id], ensure_ascii=True, separators=(',', ':'))
        handover_id = 'h-' + hashlib.sha256(key.encode('ascii')).hexdigest()
        issued = {'handover_id': handover_id, 'request_id': request_id, **asdict(report)}
        encoded = json.dumps(issued, separators=(',', ':'))
        self.connection.execute('''
            INSERT INTO handovers (handover_id, program_id, request_id, report) VALUES (?, ?, ?, ?)
        ''', (handover_id, report.program_id, request_id, encoded))
        return json.loads(encoded)

    def get_issued(self, handover_id):
        row = self.connection.execute('SELECT report FROM handovers WHERE handover_id = ?', (handover_id,)).fetchone()
        return json.loads(row['report']) if row is not None else None
