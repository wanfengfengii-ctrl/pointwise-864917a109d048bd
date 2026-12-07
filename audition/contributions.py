from dataclasses import dataclass

from program.sources import SourceKind
from program.timeline import Timeline


@dataclass(frozen=True)
class Contribution:
    source_id: str
    kind: SourceKind
    sample: int


def collect_contributions(timeline: Timeline, beat: int):
    return tuple(
        Contribution(source.source_id, source.kind, sample)
        for source, sample in timeline.active_samples(beat)
    )
