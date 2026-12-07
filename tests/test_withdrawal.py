import json
from http.client import RemoteDisconnected

from output.service import DropReply
from tests.support import RadioCase, contribution


BED = contribution('B', 'bed', 5)
TARGET = contribution('T', 'spoken', 3)


class TestWithdrawal(RadioCase):
    def test_before_playback(self):
        self.first_beats()
        outcome = self.withdraw()
        self.assertEqual(outcome['status'], 'success')
        self.assertEqual(outcome['receipt'], {'status': 'success', 'outputs': ['main', 'hall']})
        for output in ('main', 'hall'):
            self.assert_mix(self.move(output, 2), 5, [BED])
            entry = self.post('playback', output=output, program_id='P', beat=2)
            self.assert_mix(entry, 5, [BED])

    def test_entire_segment(self):
        self.seed(transform=lambda sources: sources[1].update(end=4, samples=[3, -3]))
        self.load_pair()
        self.assertEqual(self.post('preview', program_id='P', beat=3)['mix'], 4)
        self.move('main', 1)
        self.move('hall', 1)
        self.assertEqual(self.withdraw()['status'], 'success')
        for output, beat in (('main', 2), ('main', 3), ('hall', 2), ('hall', 3)):
            value = self.move(output, beat)
            if beat == 2:
                self.assert_mix(value, 5, [BED])
            else:
                self.assert_mix(value, 7, [BED, contribution('U', 'spoken', 2)])

    def test_loss_before_commit(self):
        self.first_beats()
        with self.stops.at('advance_ready', output='main', beat=2, error=DropReply()) as stop:
            request = self.async_call('advance', output='main', program_id='P', beat=2)
            stop.wait()
            self.assertEqual(self.withdraw()['status'], 'success')
            stop.release()
            with self.assertRaises(RemoteDisconnected):
                request.result(timeout=10)
        self.assertEqual(self.record('main')['next_beat'], 2)
        self.error('playback', 404, 'beat_not_played', output='main', program_id='P', beat=2)
        for output in ('hall', 'main'):
            self.assert_mix(self.move(output, 2), 5, [BED])
            self.assert_mix(self.move(output, 3), 7, [BED, contribution('U', 'spoken', 2)])

    def test_earlier_advance_obeys_later_withdrawal(self):
        self.first_beats()
        with self.stops.at('advance_ready', output='main', beat=2) as stop:
            request = self.async_call('advance', output='main', program_id='P', beat=2)
            stop.wait()
            self.assertEqual(self.withdraw()['status'], 'success')
            stop.release()
            status, playback = request.result(timeout=10)
        self.assertEqual(status, 200)
        self.assert_mix(playback, 5, [BED])
        self.assert_mix(self.move('hall', 2), 5, [BED])

    def test_after_lost_reply(self):
        self.first_beats()
        with self.stops.at('advance_committed', output='main', beat=2, error=DropReply()) as stop:
            request = self.async_call('advance', output='main', program_id='P', beat=2)
            stop.wait()
            stop.release()
            with self.assertRaises(RemoteDisconnected):
                request.result(timeout=10)
        outcome = self.withdraw()
        self.assertEqual(outcome['status'], 'rejected')
        self.assertEqual(outcome['receipt'], {'status': 'rejected', 'reason': 'target_aired', 'evidence': [{'output': 'main', 'beat': 2}]})
        self.assertEqual(self.lookup(), outcome)
        hall = self.move('hall', 2)
        main = self.post('playback', output='main', program_id='P', beat=2)
        self.assert_mix(main, 8, [BED, TARGET])
        self.assert_mix(hall, 8, [BED, TARGET])
        prefixes = [self.record(output)['entries'] for output in ('main', 'hall')]
        self.assertEqual([[entry['beat'] for entry in entries] for entries in prefixes], [[1, 2], [1, 2]])
        downstream = [[part['source_id'] for part in entries[-1]['contributions']] for entries in prefixes]
        self.assertEqual(downstream, [['B', 'T'], ['B', 'T']])
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v6',
            'input': {'program_id': 'P', 'beat': 2, 'B': 5, 'T': 3, 'reply_lost': 'after_commit'},
            'expected': ['rejected', 8, 8],
            'actual': [outcome['status'], main['mix'], hall['mix']],
            'downstream_expected': [['B', 'T'], ['B', 'T']],
            'downstream_actual': downstream,
            'code_paths': ['editorial/eligibility.py', 'editorial/decisions.py', 'output/playback.py', 'output/journal.py'],
            'oracle': '主流实录出现 T 即拒绝，厅流仍按 B=5 加 T=3 播出',
        }, ensure_ascii=False))

    def test_equal_mix_sources(self):
        self.first_beats()
        self.assert_mix(self.move('main', 2), 8, [BED, TARGET])
        self.assertEqual(self.withdraw()['status'], 'rejected')

        def move_target(sources):
            sources[0]['samples'][1] = 8
            sources[1].update(start=3, end=4)

        self.seed(program_id='other', transform=move_target)
        for output in ('main', 'hall'):
            for beat in range(self.record(output)['next_beat'], 6):
                self.move(output, beat)
        self.load_pair('other')
        self.move('main', 1, 'other')
        self.assert_mix(self.move('main', 2, 'other'), 8, [contribution('B', 'bed', 8)])
        self.assertEqual(self.withdraw(program_id='other', request_id='R2')['status'], 'success')
        self.assert_mix(self.move('main', 3, 'other'), 7, [BED, contribution('U', 'spoken', 2)])
        self.move('hall', 1, 'other')
        self.move('hall', 2, 'other')
        self.assert_mix(self.move('hall', 3, 'other'), 7, [BED, contribution('U', 'spoken', 2)])

    def test_pending_hall(self):
        self.first_beats()
        with self.stops.at('advance_committed', output='main', beat=2, error=DropReply()) as main_stop:
            main = self.async_call('advance', output='main', program_id='P', beat=2)
            main_stop.wait()
            with self.stops.at('withdraw_registered', request_id='R') as stop:
                case = self.async_call('withdraw', program_id='P', request_id='R', target='T')
                stop.wait()
                before = self.record('hall')
                self.assertEqual(self.lookup()['status'], 'pending')
                pending = self.move('hall', 2)
                self.assertEqual((pending['status'], pending['next_beat'], pending['request_id']), ('pending', 2, 'R'))
                self.assertEqual(self.record('hall'), before)
                self.assert_mix(self.move('main', 3), 7, [BED, contribution('U', 'spoken', 2)])
                main_stop.release()
                with self.assertRaises(RemoteDisconnected):
                    main.result(timeout=10)
                stop.release()
                status, result = case.result(timeout=10)
        self.assertEqual((status, result['status']), (200, 'rejected'))
        self.assert_mix(self.move('hall', 2), 8, [BED, TARGET])

    def test_pending_scope(self):
        self.seed()
        self.seed(program_id='Q')
        self.load_pair()
        for beat in range(1, 6):
            self.move('main', beat)
        self.post('load', output='main', program_id='Q')
        with self.stops.at('withdraw_registered', program_id='P') as stop:
            request = self.async_call('withdraw', program_id='P', request_id='R', target='T')
            stop.wait()
            self.assertEqual(self.move('hall', 1)['status'], 'played')
            before = self.record('hall')
            self.assertEqual(self.move('hall', 2)['status'], 'pending')
            self.assertEqual(self.record('hall'), before)
            self.assert_mix(self.move('main', 1, 'Q'), 2, [contribution('B', 'bed', 2)])
            self.assertEqual(self.lookup()['status'], 'pending')
            stop.release()
            status, result = request.result(timeout=10)
        self.assertEqual((status, result['status']), (200, 'rejected'))
        self.assert_mix(self.move('hall', 2), 8, [BED, TARGET])

    def test_commit_between_read_and_publish(self):
        self.first_beats()
        with self.stops.at('withdraw_observed', request_id='R') as observed:
            withdrawal = self.async_call('withdraw', program_id='P', request_id='R', target='T')
            self.assertEqual(observed.wait()['hits'], ())
            with self.stops.at('advance_committed', output='main', beat=2, error=DropReply()) as commit:
                main = self.async_call('advance', output='main', program_id='P', beat=2)
                commit.wait()
                commit.release()
                with self.assertRaises(RemoteDisconnected):
                    main.result(timeout=10)
            observed.release()
            status, case = withdrawal.result(timeout=10)
        self.assertEqual((status, case['status']), (200, 'rejected'))
        self.assertEqual(self.lookup(), case)
        self.assert_mix(self.move('hall', 2), 8, [BED, TARGET])
        for output in ('main', 'hall'):
            entries = self.record(output)['entries']
            self.assertEqual([entry['beat'] for entry in entries], [1, 2])
            self.assert_mix(entries[-1], 8, [BED, TARGET])

    def test_reopen_request(self):
        self.first_beats()
        self.move('main', 2)
        original = self.withdraw()
        before = [self.record(output) for output in ('main', 'hall')]
        self.reopen()
        self.assertEqual(self.lookup(), original)
        self.assertEqual(self.withdraw(), original)
        self.error('withdraw', 409, 'request_conflict', program_id='P', request_id='R', target='U')
        self.error('withdraw', 409, 'request_conflict', program_id='Q', request_id='R', target='T')
        self.error('query', 404, 'withdrawal_not_found', program_id='Q', request_id='R')
        self.error('query', 404, 'withdrawal_not_found', program_id='P', request_id='unknown')
        self.assertEqual(self.lookup(), original)
        self.assertEqual([self.record(output) for output in ('main', 'hall')], before)

    def test_reopen_pending(self):
        self.first_beats()
        with self.stops.at('withdraw_registered', request_id='R', error=DropReply()) as stop:
            request = self.async_call('withdraw', program_id='P', request_id='R', target='T')
            stop.wait()
            stop.release()
            with self.assertRaises(RemoteDisconnected):
                request.result(timeout=10)
        self.reopen()
        before = [self.record(output) for output in ('main', 'hall')]
        pending = self.lookup()
        self.assertEqual((pending['status'], pending['receipt']), ('pending', None))
        self.error('withdraw', 409, 'request_conflict', program_id='P', request_id='R', target='U')
        self.error('withdraw', 409, 'withdrawal_in_progress', program_id='P', request_id='other', target='U')
        self.assertEqual(self.move('hall', 2)['status'], 'pending')
        original = self.withdraw()
        self.assertEqual(original['status'], 'success')
        self.assertEqual(self.lookup(), original)
        self.assertEqual(self.withdraw(), original)
        self.assertEqual([self.record(output) for output in ('main', 'hall')], before)
        self.assert_mix(self.move('hall', 2), 5, [BED])

    def test_invalid_target_leaves_no_request(self):
        self.first_beats()
        for target in ('B', 'absent'):
            self.error('withdraw', 400, 'unknown_spoken_source', program_id='P', request_id='R', target=target)
            self.error('query', 404, 'withdrawal_not_found', program_id='P', request_id='R')
        self.assertEqual(self.withdraw()['status'], 'success')
