from http.client import RemoteDisconnected

from output.service import DropReply
from radio_contract import RadioError
from tests.support import RadioCase, contribution


class TestOutput(RadioCase):
    def test_independent_progress(self):
        self.first_beats()
        self.move('main', 2)
        main = self.record('main')
        hall = self.record('hall')
        self.assertEqual((main['next_beat'], hall['next_beat']), (3, 2))
        self.assertEqual([entry['beat'] for entry in main['entries']], [1, 2])
        self.assertEqual([entry['beat'] for entry in hall['entries']], [1])
        self.assert_mix(main['entries'][1], 8, [contribution('B', 'bed', 5), contribution('T', 'spoken', 3)])
        self.assert_mix(hall['entries'][0], 2, [contribution('B', 'bed', 2)])
        self.error('playback', 404, 'beat_not_played', output='hall', program_id='P', beat=2)

    def test_jump_rejected(self):
        self.first_beats()
        self.move('main', 2)
        before_hall = self.record('hall')
        before_main = self.record('main')
        self.error('advance', 409, 'unexpected_beat', output='hall', program_id='P', beat=3)
        self.assertEqual(self.record('hall'), before_hall)
        self.assertEqual(self.record('main'), before_main)
        self.assertEqual(self.move('hall', 2)['mix'], 8)
        self.assertEqual([entry['beat'] for entry in self.record('hall')['entries']], [1, 2])

    def test_load_and_reopen(self):
        self.first_beats()
        self.move('main', 2)
        self.seed(program_id='Q')
        before = [self.record(output) for output in ('main', 'hall')]
        self.reopen()
        self.assertEqual([self.record(output) for output in ('main', 'hall')], before)
        self.error('load', 409, 'output_busy', output='hall', program_id='Q')
        self.error('advance', 409, 'wrong_program', output='hall', program_id='Q', beat=2)
        self.assertEqual(self.move('hall', 2)['next_beat'], 3)
        self.assertEqual(self.move('main', 3)['next_beat'], 4)

    def test_loss_and_retry(self):
        self.first_beats()
        with self.stops.at('advance_committed', output='main', beat=2, error=DropReply()) as stop:
            request = self.async_call('advance', output='main', program_id='P', beat=2)
            stop.wait()
            stop.release()
            with self.assertRaises(RemoteDisconnected):
                request.result(timeout=10)
        self.reopen()
        self.error('advance', 409, 'unexpected_beat', output='main', program_id='P', beat=2)
        snapshot = self.record('main')
        self.assertEqual(snapshot['next_beat'], 3)
        self.assertEqual([entry['beat'] for entry in snapshot['entries']], [1, 2])
        self.assertEqual(self.post('playback', output='main', program_id='P', beat=2), snapshot['entries'][1])
        self.assertEqual(self.move('main', 3)['mix'], 7)

    def test_finished_output_can_accept_another_program(self):
        self.first_beats()
        self.seed(program_id='Q')
        for beat, mix in ((2, 8), (3, 7), (4, 0), (5, -2)):
            played = self.move('main', beat)
            self.assertEqual(played['mix'], mix)
        self.assertIsNone(played['next_beat'])
        self.error('load', 409, 'program_already_played', output='main', program_id='P')
        self.post('load', output='main', program_id='Q')
        self.assertEqual(self.move('main', 1, 'Q')['mix'], 2)
        self.assertEqual([entry['beat'] for entry in self.record('main')['entries']], [1, 2, 3, 4, 5])
        self.assertEqual(self.record('hall')['next_beat'], 2)

    def test_failed_commit_rolls_back_fact_and_position(self):
        self.first_beats()
        before = self.record('hall')
        failure = RadioError(503, 'advance_failed')
        with self.stops.at('advance_staged', output='hall', beat=2, error=failure) as stop:
            request = self.async_call('advance', output='hall', program_id='P', beat=2)
            stop.wait()
            stop.release()
            status, body = request.result(timeout=10)
        self.assertEqual((status, body['error']), (503, 'advance_failed'))
        self.assertEqual(self.record('hall'), before)
        self.assertEqual(self.move('hall', 2)['mix'], 8)
        self.assertEqual([entry['beat'] for entry in self.record('hall')['entries']], [1, 2])

    def test_concurrent_first_playback_is_unique(self):
        self.first_beats()
        with self.stops.at('advance_ready', output='main', beat=2) as stop:
            first = self.async_call('advance', output='main', program_id='P', beat=2)
            stop.wait()
            self.assertEqual(self.move('main', 2)['mix'], 8)
            stop.release()
            status, reply = first.result(timeout=10)
        self.assertEqual((status, reply['error']), (409, 'unexpected_beat'))
        self.assertEqual([entry['beat'] for entry in self.record('main')['entries']], [1, 2])
