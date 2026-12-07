from program.alternates import parse_alternates
from program.catalog import ProgramCatalog
from program.segments import make_segment
from program.sources import Source
from program.timeline import FrozenProgram, compile_timeline
from radio_contract import RadioError, require_fields, require_id


SOURCE_FIELDS = ('source_id', 'kind', 'start', 'end', 'samples')


def release(connection, *, program_id, sources, alternates=None):
    require_id(program_id, 'program_id')
    if not isinstance(sources, list):
        raise RadioError(400, 'invalid_sources', 'sources must be an array of segments')
    segments = []
    for item in sources:
        require_fields(item, SOURCE_FIELDS)
        source = Source.from_fields(item['source_id'], item['kind'])
        segments.append(make_segment(source, item['start'], item['end'], item['samples']))
    timeline = compile_timeline(segments)
    group = parse_alternates(alternates, timeline.segments) if alternates is not None else None
    program = FrozenProgram(program_id, timeline, group)
    program_id = ProgramCatalog(connection).insert_frozen(program)
    return {'program_id': program_id, 'status': 'frozen'}
