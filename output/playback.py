from dataclasses import dataclass

from audition.contributions import Contribution, collect_contributions
from audition.mix import mix_contributions
from editorial.ledger import WithdrawalLedger
from editorial.requests import WithdrawalStatus
from output.journal import PlaybackEntry, PlaybackJournal
from output.progress import advance_position, require_next_beat
from output.store import PlaybackStore
from program.catalog import ProgramCatalog
from radio_contract import require_id, require_output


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

    result = mix_contributions(part for part in contributions if part.source_id not in excluded)
    updated = advance_position(position, program.timeline)
    PlaybackJournal(connection).append(PlaybackEntry(output, program_id, beat, result.mix, result.contributions))
    store.save_progress(updated)
    return AdvanceResult('played', output, program_id, beat, updated.next_beat, result.mix, result.contributions)
