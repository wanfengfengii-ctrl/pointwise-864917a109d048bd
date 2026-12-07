from dataclasses import asdict, dataclass

from output.progress import initial_position
from output.store import PlaybackStore
from program.catalog import ProgramCatalog
from radio_contract import RadioError, require_output


@dataclass(frozen=True)
class LoadResult:
    status: str
    output: str
    program_id: str
    next_beat: int


def load(connection, *, output, program_id):
    require_output(output)
    program = ProgramCatalog(connection).get_frozen(program_id)
    store = PlaybackStore(connection)
    if store.get_active(output) is not None:
        raise RadioError(409, 'output_busy')
    if store.get_progress(output, program_id) is not None:
        raise RadioError(409, 'program_already_played')
    position = initial_position(output, program)
    store.attach(position)
    return asdict(LoadResult('loaded', output, program_id, position.next_beat))
