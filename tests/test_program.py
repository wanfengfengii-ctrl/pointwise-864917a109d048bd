from tests.support import RadioCase, contribution


class TestProgram(RadioCase):
    def test_preview_contributions(self):
        self.seed()
        original = self.post('preview', program_id='P', beat=2)
        excluded = self.post('preview', program_id='P', beat=2, exclude='T')
        self.assert_mix(original, 8, [contribution('B', 'bed', 5), contribution('T', 'spoken', 3)])
        self.assert_mix(excluded, 5, [contribution('B', 'bed', 5)])
        self.assertEqual((original['program_id'], original['beat']), ('P', 2))

    def test_bad_sample_count(self):
        invalid = [
            {'source_id': 'B', 'kind': 'bed', 'start': 1, 'end': 2, 'samples': [5]},
            {'source_id': 'T', 'kind': 'spoken', 'start': 2, 'end': 4, 'samples': [3]},
        ]
        self.error('release', 400, 'bad_sample_count', program_id='bad', sources=invalid)
        self.error('preview', 404, 'program_not_found', program_id='bad', beat=1)
        self.error('load', 404, 'program_not_found', output='main', program_id='bad')
        invalid[1]['samples'] = [3, -3]
        self.post('release', program_id='bad', sources=invalid)
        self.assertEqual(self.post('preview', program_id='bad', beat=3)['mix'], -3)

    def test_immutable_catalog(self):
        original = self.seed()
        self.seed(program_id='editor-copy', transform=lambda sources: sources[0]['samples'].__setitem__(1, 20))
        self.reopen()
        self.assertEqual(self.post('release', **original), {'program_id': 'P', 'status': 'frozen'})
        original['sources'][0]['samples'][1] = 90
        self.error('release', 409, 'program_conflict', **original)
        self.assertEqual(self.post('preview', program_id='P', beat=2)['mix'], 8)
        self.assertEqual(self.post('preview', program_id='editor-copy', beat=2)['mix'], 23)

    def test_signed_empty_and_zero(self):
        self.seed()
        for beat, mix, sources in (
            (3, 7, [contribution('B', 'bed', 5), contribution('U', 'spoken', 2)]),
            (4, 0, []),
            (5, -2, [contribution('C', 'bed', -2)]),
        ):
            with self.subTest(beat=beat):
                self.assert_mix(self.post('preview', program_id='P', beat=beat), mix, sources)
        self.seed(program_id='zero', transform=lambda sources: sources.append(
            {'source_id': 'Z', 'kind': 'spoken', 'start': 4, 'end': 5, 'samples': [0]}
        ))
        self.assert_mix(self.post('preview', program_id='zero', beat=4), 0, [contribution('Z', 'spoken', 0)])

    def test_target_identity_and_preview_errors(self):
        self.seed(transform=lambda sources: sources[2].update(start=2, end=3, samples=[3]))
        original = self.post('preview', program_id='P', beat=2)
        excluded = self.post('preview', program_id='P', beat=2, exclude='T')
        bed = contribution('B', 'bed', 5)
        other = contribution('U', 'spoken', 3)
        self.assert_mix(original, 11, [bed, contribution('T', 'spoken', 3), other])
        self.assert_mix(excluded, 8, [bed, other])
        self.assert_mix(self.post('preview', program_id='P', beat=1, exclude='T'), 2, [contribution('B', 'bed', 2)])
        for target in ('B', 'unknown'):
            self.error('preview', 400, 'unknown_spoken_source', program_id='P', beat=2, exclude=target)
        self.error('preview', 400, 'beat_outside_program', program_id='P', beat=6)
        self.error('preview', 400, 'invalid_integer', program_id='P', beat=True)

    def test_duplicate_and_noninteger_samples_are_rejected(self):
        segment = {'source_id': 'B', 'kind': 'bed', 'start': 1, 'end': 2, 'samples': [5]}
        self.error('release', 400, 'duplicate_source', program_id='duplicate', sources=[segment, segment])
        self.error('preview', 404, 'program_not_found', program_id='duplicate', beat=1)
        for sample in (True, 1.25, None):
            with self.subTest(sample=sample):
                self.error('release', 400, 'invalid_integer', program_id='bad', sources=[{**segment, 'samples': [sample]}])
        self.error('preview', 404, 'program_not_found', program_id='bad', beat=1)
