from dataclasses import asdict

from audition.compare import compare_exclusion
from audition.contributions import Contribution, collect_contributions
from audition.mix import mix_contributions
from editorial.selection import ALTERNATES_POLICY, SelectionStore
from program.catalog import ProgramCatalog
from program.sources import SourceKind
from radio_contract import RadioError, require_int


def preview(connection, *, program_id, beat, exclude=None):
    require_int(beat, 'beat')
    program = ProgramCatalog(connection).get_frozen(program_id)
    group = program.alternates
    if group is None:
        if exclude is None:
            result = mix_contributions(collect_contributions(program.timeline, beat))
        else:
            result = compare_exclusion(program.timeline, beat, exclude).excluded
        return {'program_id': program_id, 'beat': beat, 'exclude': exclude, **asdict(result)}
    if exclude is not None:
        raise RadioError(400, 'invalid_fields', 'exclude is only available for ordinary programs')
    active = program.timeline.active_samples(beat)
    selection = SelectionStore(connection).find(program_id)
    if selection is not None:
        chosen = (selection.source_id,)
        rendered = selection.render()
    else:
        chosen = group.source_ids
        rendered = None
    candidates = []
    for source_id in chosen:
        parts = [
            Contribution(source.source_id, source.kind, sample)
            for source, sample in active
            if source.kind is SourceKind.BED or source.source_id == source_id
        ]
        candidates.append({'source_id': source_id, **asdict(mix_contributions(parts))})
    return {
        'program_id': program_id,
        'beat': beat,
        'policy': ALTERNATES_POLICY,
        'selection': rendered,
        'candidates': candidates,
    }
