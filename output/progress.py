from dataclasses import dataclass

from program.timeline import FrozenProgram
from radio_contract import RadioError, require_int


@dataclass(frozen=True)
class PlaybackPosition:
    output: str
    program_id: str
    next_beat: int | None


def initial_position(output, program: FrozenProgram):
    return PlaybackPosition(output, program.program_id, program.timeline.start)


def require_next_beat(position, program_id, beat):
    require_int(beat, 'beat')
    if position is None or position.next_beat is None:
        raise RadioError(409, 'output_idle')
    if position.program_id != program_id:
        raise RadioError(409, 'wrong_program', 'the output has another program loaded')
    if position.next_beat != beat:
        raise RadioError(409, 'unexpected_beat', f'next beat is {position.next_beat}')
    return position


def advance_position(position, timeline):
    following = position.next_beat + 1
    if following == timeline.end:
        following = None
    return PlaybackPosition(position.output, position.program_id, following)
