from dataclasses import dataclass

from handover.cut import HandoverCut
from output.journal import PlaybackEntry
from radio_contract import OUTPUTS, RadioError


@dataclass(frozen=True)
class OutputReport:
    output: str
    through_beat: int | None
    next_beat: int | None
    entries: tuple[PlaybackEntry, ...]


@dataclass(frozen=True)
class HandoverReport:
    program_id: str
    start_beat: int
    end_beat: int
    outputs: tuple[OutputReport, ...]
    withdrawals: tuple[dict, ...]


@dataclass(frozen=True)
class PairedHandoverReport(HandoverReport):
    selection: dict | None


def reconcile_cut(cut: HandoverCut):
    if tuple(item.output for item in cut.outputs) != OUTPUTS:
        raise RadioError(503, 'inconsistent_cut', 'both output cuts are required')
    reports = []
    for output in cut.outputs:
        expected_beat = cut.start_beat
        for entry in output.entries:
            if (entry.output != output.output or entry.program_id != cut.program_id
                    or entry.beat != expected_beat or entry.beat >= cut.end_beat):
                raise RadioError(503, 'inconsistent_cut', 'journal entries must form an actual prefix')
            source_ids = {part.source_id for part in entry.contributions}
            if len(source_ids) != len(entry.contributions) or sum(part.sample for part in entry.contributions) != entry.mix:
                raise RadioError(503, 'inconsistent_cut', 'stored mix and sources disagree')
            expected_beat += 1
        last = expected_beat - 1 if output.entries else None
        if output.through_beat != last:
            raise RadioError(503, 'inconsistent_cut', 'output cut does not match its journal prefix')
        remaining = expected_beat if expected_beat < cut.end_beat else None
        reports.append(OutputReport(output.output, last, remaining, output.entries))
    if cut.paired:
        return PairedHandoverReport(
            cut.program_id, cut.start_beat, cut.end_beat, tuple(reports), cut.withdrawals, cut.selection
        )
    return HandoverReport(cut.program_id, cut.start_beat, cut.end_beat, tuple(reports), cut.withdrawals)
