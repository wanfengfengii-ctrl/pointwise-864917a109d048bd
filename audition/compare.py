from dataclasses import dataclass

from audition.contributions import collect_contributions
from audition.mix import MixResult, mix_contributions
from program.sources import require_spoken_source


@dataclass(frozen=True)
class PreviewComparison:
    original: MixResult
    excluded: MixResult


def compare_exclusion(timeline, beat, source_id):
    target = require_spoken_source(timeline.sources, source_id)
    contributions = collect_contributions(timeline, beat)
    remaining = (item for item in contributions if item.source_id != target.source_id)
    return PreviewComparison(mix_contributions(contributions), mix_contributions(remaining))
