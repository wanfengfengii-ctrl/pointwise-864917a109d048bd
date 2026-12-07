from dataclasses import dataclass

from output.journal import PlaybackJournal
from radio_contract import OUTPUTS


@dataclass(frozen=True)
class AirtimeHit:
    output: str
    beat: int


@dataclass(frozen=True)
class AirtimeEvidence:
    hits: tuple[AirtimeHit, ...]


def inspect_target_airtime(connection, request):
    journal = PlaybackJournal(connection)
    hits = []
    for output in OUTPUTS:
        for entry in journal.read_prefix(output, request.program_id):
            if any(part.source_id == request.target for part in entry.contributions):
                hits.append(AirtimeHit(output, entry.beat))
    return AirtimeEvidence(tuple(hits))
