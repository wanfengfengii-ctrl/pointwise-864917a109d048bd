import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread

from output.service import RadioService, post_json, serve


SAMPLE = Path(__file__).resolve().parent.parent / 'examples' / 'shift.json'


def contribution(source_id, kind, sample):
    return {'source_id': source_id, 'kind': kind, 'sample': sample}


class Stop:
    def __init__(self, point, criteria, error):
        self.point = point
        self.criteria = criteria
        self.error = error
        self.reached = Event()
        self.resume = Event()
        self.details = None

    def wait(self):
        if not self.reached.wait(8):
            raise AssertionError(f'HTTP request did not reach {self.point}')
        return self.details

    def release(self):
        self.resume.set()


class Checkpoints:
    def __init__(self):
        self._lock = Lock()
        self._stops = []

    @contextmanager
    def at(self, point, *, error=None, **criteria):
        stop = Stop(point, criteria, error)
        with self._lock:
            self._stops.append(stop)
        try:
            yield stop
        finally:
            stop.release()
            with self._lock:
                self._stops.remove(stop)

    def __call__(self, point, details):
        with self._lock:
            stop = next((
                item for item in self._stops
                if item.point == point and not item.reached.is_set()
                and all(details.get(key) == value for key, value in item.criteria.items())
            ), None)
            if stop is None:
                return
            stop.details = details
            stop.reached.set()
        if not stop.resume.wait(12):
            raise RuntimeError(f'checkpoint {point} was not released')
        if stop.error is not None:
            raise stop.error


class RadioCase(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix='radio-test-')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'broadcast.sqlite3'
        self.stops = Checkpoints()
        self.workers = ThreadPoolExecutor(max_workers=4)
        self.addCleanup(self.workers.shutdown)
        self.server = None
        self.addCleanup(self.stop_service)
        self.start_service()

    def start_service(self):
        self.server = serve(RadioService(self.path, checkpoint=self.stops))
        self.thread = Thread(target=self.server.serve_forever)
        self.thread.start()

    def stop_service(self):
        if self.server is not None:
            self.server.shutdown()
            self.thread.join()
            self.server.server_close()
            self.server = None

    def reopen(self):
        self.stop_service()
        self.start_service()

    def call(self, op, **body):
        return post_json(self.server.server_port, op, body)

    def async_call(self, op, **body):
        return self.workers.submit(post_json, self.server.server_port, op, body)

    def post(self, op, *, http=200, **body):
        status, reply = self.call(op, **body)
        self.assertEqual(status, http, reply)
        return reply

    def error(self, op, http, code, **body):
        response = self.post(op, http=http, **body)
        self.assertEqual(response['error'], code)

    def seed(self, *, program_id='P', transform=None):
        body = json.loads(SAMPLE.read_text(encoding='utf-8'))['steps'][0]['body']
        body['program_id'] = program_id
        if transform is not None:
            transform(body['sources'])
        self.post('release', **body)
        return body

    def load_pair(self, program_id='P'):
        for output in ('main', 'hall'):
            self.post('load', output=output, program_id=program_id)

    def move(self, output, beat, program_id='P'):
        return self.post('advance', output=output, program_id=program_id, beat=beat)

    def record(self, output, program_id='P'):
        return self.post('playback', output=output, program_id=program_id)

    def first_beats(self):
        self.seed()
        self.load_pair()
        self.move('main', 1)
        self.move('hall', 1)

    def withdraw(self, target='T', request_id='R', program_id='P'):
        return self.post('withdraw', program_id=program_id, request_id=request_id, target=target)

    def lookup(self, request_id='R', program_id='P'):
        return self.post('query', program_id=program_id, request_id=request_id)

    def assert_mix(self, result, value, expected_sources):
        self.assertEqual(result['mix'], value)
        self.assertEqual(result['contributions'], expected_sources)
