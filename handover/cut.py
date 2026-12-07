from dataclasses import dataclass

from editorial.receipts import read_visible_receipts
from output.journal import PlaybackEntry, PlaybackJournal
from radio_contract import OUTPUTS


@dataclass(frozen=True)
class OutputCut:
    output: str
    through_beat: int | None
    entries: tuple[PlaybackEntry, ...]


@dataclass(frozen=True)
class HandoverCut:
    program_id: str
    start_beat: int
    end_beat: int
    outputs: tuple[OutputCut, ...]
    withdrawals: tuple[dict, ...]


def capture_cut(connection, program):
    journal = PlaybackJournal(connection)
    outputs = []
    for output in OUTPUTS:
        entries = journal.read_prefix(output, program.program_id)
        through_beat = entries[-1].beat if entries else None
        outputs.append(OutputCut(output, through_beat, entries))
    withdrawals = read_visible_receipts(connection, program.program_id)
    return HandoverCut(program.program_id, program.timeline.start, program.timeline.end, tuple(outputs), withdrawals)
