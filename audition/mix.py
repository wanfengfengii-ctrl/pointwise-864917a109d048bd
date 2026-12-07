from dataclasses import dataclass

from audition.contributions import Contribution


@dataclass(frozen=True)
class MixResult:
    mix: int
    contributions: tuple[Contribution, ...]


def mix_contributions(contributions):
    participants = tuple(contributions)
    return MixResult(sum(item.sample for item in participants), participants)
