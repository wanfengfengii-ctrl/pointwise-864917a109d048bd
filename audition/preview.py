from dataclasses import asdict

from audition.compare import compare_exclusion
from audition.contributions import collect_contributions
from audition.mix import mix_contributions
from program.catalog import ProgramCatalog
from radio_contract import require_int


def preview(connection, *, program_id, beat, exclude=None):
    require_int(beat, 'beat')
    program = ProgramCatalog(connection).get_frozen(program_id)
    if exclude is None:
        result = mix_contributions(collect_contributions(program.timeline, beat))
    else:
        result = compare_exclusion(program.timeline, beat, exclude).excluded
    return {'program_id': program_id, 'beat': beat, 'exclude': exclude, **asdict(result)}
