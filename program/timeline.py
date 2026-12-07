from dataclasses import dataclass

from program.alternates import AlternatesGroup
from program.segments import Segment
from program.sources import validate_unique_sources
from radio_contract import RadioError, require_int


@dataclass(frozen=True)
class Timeline:
    start: int
    end: int
    segments: tuple[Segment, ...]

    @property
    def sources(self):
        return tuple(segment.source for segment in self.segments)

    def contains_beat(self, beat):
        return self.start <= beat < self.end

    def active_samples(self, beat):
        require_int(beat, 'beat')
        if not self.contains_beat(beat):
            raise RadioError(400, 'beat_outside_program')
        active = []
        for segment in self.segments:
            sample = segment.sample_at(beat)
            if sample is not None:
                active.append((segment.source, sample))
        return tuple(active)


@dataclass(frozen=True)
class FrozenProgram:
    program_id: str
    timeline: Timeline
    alternates: AlternatesGroup | None = None


def compile_timeline(segments):
    segments = tuple(segments)
    if not segments:
        raise RadioError(400, 'empty_program', 'at least one segment is required')
    validate_unique_sources(segment.source for segment in segments)
    return Timeline(
        min(segment.start for segment in segments),
        max(segment.end for segment in segments),
        segments,
    )
