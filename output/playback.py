from dataclasses import dataclass

from audition.contributions import Contribution, collect_contributions
from audition.mix import mix_contributions
from editorial.ledger import WithdrawalLedger
from editorial.requests import WithdrawalStatus
from editorial.selection import ALTERNATES_POLICY, Selection, SelectionStore
from output.journal import PlaybackEntry, PlaybackJournal
from output.progress import advance_position, require_next_beat
from output.store import PlaybackStore
from program.catalog import ProgramCatalog
from program.sources import SourceKind
from radio_contract import AcceptedReply, require_id, require_output


@dataclass(frozen=True)
class AdvanceResult:
    status: str
    output: str
    program_id: str
    beat: int
    next_beat: int | None
    mix: int | None = None
    contributions: tuple[Contribution, ...] = ()
    request_id: str | None = None


def advance(connection, *, output, program_id, beat):
    require_output(output)
    require_id(program_id, 'program_id')
    store = PlaybackStore(connection)
    position = require_next_beat(store.get_active(output), program_id, beat)
    program = ProgramCatalog(connection).get_frozen(program_id)
    contributions = collect_contributions(program.timeline, beat)
    audible = {part.source_id for part in contributions}
    excluded = set()

    # The caller holds the write transaction from this read through append.
    for record in WithdrawalLedger(connection).list_for_program(program_id):
        request = record.request
        if request.target not in audible:
            continue
        if record.status == WithdrawalStatus.PENDING:
            return AdvanceResult('pending', output, program_id, beat, beat, request_id=request.request_id)
        if record.status == WithdrawalStatus.SUCCESS:
            excluded.add(request.target)

    staged_selection = None
    group = program.alternates
    if group is not None and group.first_id in audible:
        active = {part.source_id: part.sample for part in contributions}
        beds = [part for part in contributions if part.source_id not in group.source_ids]
        selection = SelectionStore(connection).find(program_id)
        if selection is not None:
            spoken = Contribution(selection.source_id, SourceKind.SPOKEN, active[selection.source_id])
            result = mix_contributions([*beds, spoken])
        elif active[group.first_id] == active[group.second_id]:
            spoken = Contribution(group.common_id, SourceKind.SPOKEN, active[group.first_id])
            result = mix_contributions([*beds, spoken])
        elif ALTERNATES_POLICY == 'editor':
            raise AcceptedReply({'status': 'pending', 'next_beat': beat})
        else:
            spoken = Contribution(group.first_id, SourceKind.SPOKEN, active[group.first_id])
            result = mix_contributions([*beds, spoken])
            staged_selection = Selection(
                program_id, group.first_id, {'type': 'on_air', 'output': output, 'beat': beat}
            )
    else:
        result = mix_contributions(part for part in contributions if part.source_id not in excluded)

    updated = advance_position(position, program.timeline)
    PlaybackJournal(connection).append(PlaybackEntry(output, program_id, beat, result.mix, result.contributions))
    if staged_selection is not None:
        SelectionStore(connection).save(staged_selection)
    store.save_progress(updated)
    return AdvanceResult('played', output, program_id, beat, updated.next_beat, result.mix, result.contributions)
