import hashlib

from radio_contract import RadioError
from tests.support import RadioCase, contribution


class TestHandover(RadioCase):
    def test_fixed_cut(self):
        self.first_beats()
        self.move('main', 2)
        signed = self.post('issue', program_id='P', request_id='H')
        main, hall = signed['outputs']
        self.assertEqual([item['output'] for item in signed['outputs']], ['main', 'hall'])
        self.assertEqual((main['through_beat'], hall['through_beat']), (2, 1))
        self.assertEqual((main['next_beat'], hall['next_beat']), (3, 2))
        self.assertEqual([[entry['beat'] for entry in item['entries']] for item in signed['outputs']], [[1, 2], [1]])
        self.assert_mix(main['entries'][1], 8, [contribution('B', 'bed', 5), contribution('T', 'spoken', 3)])
        self.move('hall', 2)
        self.assertEqual(self.post('read', handover_id=signed['handover_id']), signed)
        self.assertEqual(self.post('issue', program_id='P', request_id='H'), signed)

    def test_frozen_receipt(self):
        self.first_beats()
        self.move('main', 2)
        with self.stops.at('withdraw_registered', request_id='R') as stop:
            request = self.async_call('withdraw', program_id='P', request_id='R', target='T')
            stop.wait()
            pending = self.lookup()
            self.assertEqual(pending['status'], 'pending')
            signed = self.post('issue', program_id='P', request_id='H')
            self.assertEqual(signed['withdrawals'], [pending])
            self.assertEqual([item['through_beat'] for item in signed['outputs']], [2, 1])
            stop.release()
            status, decision = request.result(timeout=10)
        self.assertEqual((status, decision['status']), (200, 'rejected'))
        self.move('hall', 2)
        self.assertEqual(self.lookup(), decision)
        self.assertEqual(self.post('read', handover_id=signed['handover_id']), signed)
        updated = self.post('issue', program_id='P', request_id='H2')
        self.assertEqual(updated['withdrawals'], [decision])
        self.assertEqual([item['through_beat'] for item in updated['outputs']], [2, 2])

    def test_failed_issue_can_be_retried(self):
        self.first_beats()
        expected_key = 'h-' + hashlib.sha256(b'["P","H"]').hexdigest()
        fail = RadioError(503, 'issue_failed')
        with self.stops.at('handover_staged', request_id='H', error=fail) as stop:
            request = self.async_call('issue', program_id='P', request_id='H')
            self.assertEqual(stop.wait()['handover_id'], expected_key)
            stop.release()
            status, failure = request.result(timeout=10)
        self.assertEqual((status, failure['error']), (503, 'issue_failed'))
        self.assertNotIn('handover_id', failure)
        self.error('read', 404, 'handover_not_found', handover_id=expected_key)
        self.move('main', 2)
        recovered = self.post('issue', program_id='P', request_id='H')
        self.assertEqual(recovered['handover_id'], expected_key)
        self.assertEqual([item['through_beat'] for item in recovered['outputs']], [2, 1])
        self.assertEqual(self.post('read', handover_id=expected_key), recovered)

    def test_reopen_read(self):
        self.first_beats()
        receipt = self.withdraw()
        signed = self.post('issue', program_id='P', request_id='H')
        self.assertEqual(signed['withdrawals'], [receipt])
        self.move('main', 2)
        self.move('hall', 2)
        self.reopen()
        self.assertEqual(self.post('read', handover_id=signed['handover_id']), signed)
        self.assertEqual(self.post('issue', program_id='P', request_id='H'), signed)
        self.assertEqual(self.lookup(), receipt)
        self.error('read', 404, 'handover_not_found', handover_id='missing')

    def test_empty_prefix_and_other_program_receipts(self):
        self.first_beats()
        self.withdraw()
        self.seed(program_id='Q')
        signed = self.post('issue', program_id='Q', request_id='H')
        self.assertEqual(signed['withdrawals'], [])
        for item in signed['outputs']:
            self.assertEqual(item['entries'], [])
            self.assertIsNone(item['through_beat'])
            self.assertEqual(item['next_beat'], 1)
