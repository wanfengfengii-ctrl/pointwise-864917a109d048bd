from dataclasses import dataclass

from program.sources import SourceKind
from radio_contract import RadioError, require_fields, require_id


ALTERNATES_FIELDS = ('source_ids', 'common_id')


@dataclass(frozen=True)
class AlternatesGroup:
    first_id: str
    second_id: str
    common_id: str

    @property
    def source_ids(self):
        return (self.first_id, self.second_id)

    def render(self):
        return {'source_ids': list(self.source_ids), 'common_id': self.common_id}


def parse_alternates(value, segments):
    require_fields(value, ALTERNATES_FIELDS)
    source_ids = value['source_ids']
    if not isinstance(source_ids, list) or len(source_ids) != 2:
        raise RadioError(400, 'invalid_alternates', 'source_ids must list exactly two spoken sources')
    first_id = require_id(source_ids[0], 'source_ids')
    second_id = require_id(source_ids[1], 'source_ids')
    if first_id == second_id:
        raise RadioError(400, 'invalid_alternates', 'source_ids must name two different sources')
    common_id = require_id(value['common_id'], 'common_id')
    by_id = {segment.source.source_id: segment for segment in segments}
    if common_id in by_id:
        raise RadioError(400, 'invalid_alternates', 'common_id must differ from every source_id')
    domain = None
    for candidate in (first_id, second_id):
        segment = by_id.get(candidate)
        if segment is None or segment.source.kind is not SourceKind.SPOKEN:
            raise RadioError(400, 'unknown_spoken_source', f'{candidate} is not a spoken source in this program')
        if domain is None:
            domain = (segment.start, segment.end)
        elif (segment.start, segment.end) != domain:
            raise RadioError(400, 'invalid_alternates', 'candidates must share the same beat domain')
    for segment in segments:
        if segment.source.source_id in (first_id, second_id):
            continue
        if segment.source.kind is not SourceKind.BED:
            raise RadioError(400, 'invalid_alternates', 'sources outside the candidate pair must be beds')
    return AlternatesGroup(first_id, second_id, common_id)
