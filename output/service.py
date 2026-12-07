import argparse
import json
import logging
import sqlite3
from dataclasses import asdict
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from audition.preview import preview
from editorial.decisions import withdraw
from editorial.ledger import WithdrawalLedger
from editorial.receipts import query
from editorial.selection import SelectionStore, select
from handover.issue import issue
from handover.read import read
from handover.store import HandoverStore
from output.journal import PlaybackJournal
from output.load import load
from output.playback import advance
from output.store import PlaybackStore
from program.catalog import ProgramCatalog
from program.release import release
from radio_contract import AcceptedReply, RadioError, require_fields, require_int, require_output
from radio_db import Database, transaction


class DropReply(Exception):
    """Used by an in-process checkpoint to close HTTP without a response."""


def playback_snapshot(connection, *, output, program_id, beat=None):
    require_output(output)
    ProgramCatalog(connection).get_frozen(program_id)
    store = PlaybackStore(connection)
    journal = PlaybackJournal(connection)
    position = store.get_progress(output, program_id)
    if beat is None:
        return {
            'output': output,
            'program_id': program_id,
            'next_beat': position.next_beat if position else None,
            'loaded': position is not None,
            'entries': [asdict(entry) for entry in journal.read_prefix(output, program_id)],
        }
    require_int(beat, 'beat')
    entry = journal.get_beat(output, program_id, beat)
    if entry is None:
        raise RadioError(404, 'beat_not_played')
    return asdict(entry)


# Each route declares its wire fields independently of the Python handler signature.
ROUTES = {
    'release': (release, ('program_id', 'sources'), ('alternates',), True),
    'preview': (preview, ('program_id', 'beat'), ('exclude',), False),
    'load': (load, ('output', 'program_id'), (), True),
    'advance': (advance, ('output', 'program_id', 'beat'), (), True),
    'withdraw': (withdraw, ('program_id', 'request_id', 'target'), (), True),
    'query': (query, ('program_id', 'request_id'), (), False),
    'select': (select, ('program_id', 'request_id', 'source_id'), (), True),
    'issue': (issue, ('program_id', 'request_id'), (), True),
    'read': (read, ('handover_id',), (), False),
    'playback': (playback_snapshot, ('output', 'program_id'), ('beat',), False),
}


class RadioService:
    def __init__(self, database_path, *, checkpoint=None):
        self.database = Database(database_path)
        self.checkpoint = checkpoint

    def initialize(self):
        with self.database.connect() as connection, transaction(connection, write=True):
            ProgramCatalog(connection).initialize()
            PlaybackStore(connection).initialize()
            PlaybackJournal(connection).initialize()
            WithdrawalLedger(connection).initialize()
            SelectionStore(connection).initialize()
            HandoverStore(connection).initialize()

    def dispatch(self, operation, payload):
        route = ROUTES.get(operation)
        if route is None:
            raise RadioError(404, 'operation_not_found')
        handler, required, optional, write = route
        require_fields(payload, required, optional)
        with self.database.connect() as connection:
            if operation == 'withdraw':
                return handler(connection, **payload, checkpoint=self.checkpoint)
            if operation == 'advance':
                return self._advance(connection, payload)
            with transaction(connection, write=write):
                if operation == 'issue':
                    return handler(connection, **payload, checkpoint=self.checkpoint)
                return handler(connection, **payload)

    def _advance(self, connection, payload):
        if self.checkpoint is not None:
            self.checkpoint('advance_ready', dict(payload))
        with transaction(connection, write=True):
            result = advance(connection, **payload)
            if self.checkpoint is not None and result.status == 'played':
                self.checkpoint('advance_staged', dict(payload))
        if self.checkpoint is not None and result.status == 'played':
            self.checkpoint('advance_committed', dict(payload))
        return asdict(result)


def _invalid_json_constant(value):
    raise ValueError(f'invalid JSON constant {value}')


class RadioHTTPServer(ThreadingHTTPServer):
    daemon_threads = False


def serve(service, port=0):
    service.initialize()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_POST(self):
            try:
                payload = self._body()
                result = service.dispatch(self.path.removeprefix('/'), payload)
                self._send(200, result)
            except DropReply:
                self.close_connection = True
            except AcceptedReply as exc:
                self._send(202, exc.body)
            except RadioError as exc:
                self._send(exc.status, exc.body())
            except sqlite3.Error:
                logging.exception('radio database operation failed')
                self._send(503, {'error': 'database_unavailable', 'message': 'database operation failed'})
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True
            except Exception:
                logging.exception('radio request failed')
                self._send(500, {'error': 'internal_error', 'message': 'request failed'})

        def _body(self):
            try:
                size = int(self.headers.get('Content-Length', '0'))
            except ValueError as exc:
                raise RadioError(400, 'invalid_body_length') from exc
            if size > 1_048_576:
                raise RadioError(413, 'body_too_large')
            if size <= 0:
                raise RadioError(400, 'invalid_body_length')
            try:
                return json.loads(self.rfile.read(size).decode('utf-8'), parse_constant=_invalid_json_constant)
            except (ValueError, RecursionError) as exc:
                raise RadioError(400, 'invalid_json') from exc

        def _send(self, status, body):
            payload = json.dumps(body, separators=(',', ':')).encode('utf-8')
            try:
                self.send_response(status)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

    return RadioHTTPServer(('127.0.0.1', port), Handler)


def post_json(port, operation, payload):
    connection = HTTPConnection('127.0.0.1', port, timeout=15)
    try:
        body = json.dumps(payload, separators=(',', ':')).encode('utf-8')
        connection.request('POST', '/' + operation, body=body, headers={'Content-Type': 'application/json'})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def demo():
    path = Path(__file__).resolve().parent.parent / 'examples' / 'shift.json'
    steps = json.loads(path.read_text(encoding='utf-8'))['steps']
    with TemporaryDirectory(prefix='radio-demo-') as directory:
        server = serve(RadioService(Path(directory) / 'radio.sqlite3'))
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            port = server.server_port
            results = {}
            for step in steps:
                status, result = post_json(port, step['op'], step['body'])
                expected = step['expect']
                actual = {key: result.get(key) for key in expected}
                if status != 200 or actual != expected:
                    raise RuntimeError(f'{step["id"]}: expected {expected}, got {status} {result}')
                results[step['id']] = result
                print(json.dumps({'step': step['id'], 'result': result}, ensure_ascii=False))
            signed = results['cut']
            status, recovered = post_json(port, 'read', {'handover_id': signed['handover_id']})
            if status != 200 or recovered != signed:
                raise RuntimeError('handover readback differs from the signed report')
            actual = [results[name]['mix'] for name in ('main_second', 'hall_second')]
            downstream = [route['entries'][-1]['mix'] for route in recovered['outputs']]
            if actual != [5, 5] or downstream != [5, 5]:
                raise RuntimeError('withdrawal did not carry into both signed prefixes')
            print('POINTWISE_SCENARIO ' + json.dumps({
                'case_id': 'v5',
                'input': {'program_id': 'P', 'beat': 2, 'bed': 5, 'target_sample': 3, 'target': 'T'},
                'expected': [5, 5],
                'actual': actual,
                'downstream_expected': [5, 5],
                'downstream_actual': downstream,
                'code_paths': ['editorial/decisions.py', 'output/playback.py', 'handover/cut.py'],
                'oracle': '手算去掉 T=3 后只剩 B=5，两路签存末拍均应为 5',
            }, ensure_ascii=False))
        finally:
            server.shutdown()
            worker.join()
            server.server_close()


def main(argv=None):
    parser = argparse.ArgumentParser(description='Community radio playout service')
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('serve', help='run the loopback HTTP service')
    run.add_argument('--db', type=Path, required=True)
    run.add_argument('--port', type=int, default=8765)
    commands.add_parser('demo', help='run a complete shift against a fresh local server')
    args = parser.parse_args(argv)
    if args.command == 'demo':
        demo()
        return
    with serve(RadioService(args.db), args.port) as server:
        print(f'Listening on 127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
