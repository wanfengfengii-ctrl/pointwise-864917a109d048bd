from dataclasses import dataclass

from program.sources import Source
from radio_contract import RadioError, require_int


@dataclass(frozen=True)
class Segment:
    source: Source
    start: int
    end: int
    samples: tuple[int, ...]

    def covers(self, beat):
        return self.start <= beat < self.end

    def sample_at(self, beat):
        if self.covers(beat):
            return self.samples[beat - self.start]
        return None


def make_segment(source, start, end, samples):
    require_int(start, 'start')
    require_int(end, 'end')
    if end <= start:
        raise RadioError(400, 'invalid_segment_range', 'segment end must be greater than start')
    if not isinstance(samples, (list, tuple)) or len(samples) != end - start:
        raise RadioError(400, 'bad_sample_count', 'one sample is required for each beat in the interval')
    values = tuple(require_int(sample, 'sample') for sample in samples)
    return Segment(source, start, end, values)
