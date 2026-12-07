from dataclasses import dataclass
from enum import StrEnum

from radio_contract import RadioError, require_id


class SourceKind(StrEnum):
    BED = 'bed'
    SPOKEN = 'spoken'


@dataclass(frozen=True)
class Source:
    source_id: str
    kind: SourceKind

    @classmethod
    def from_fields(cls, source_id, kind):
        require_id(source_id, 'source_id')
        try:
            return cls(source_id, SourceKind(kind))
        except ValueError as exc:
            raise RadioError(400, 'invalid_source_kind', 'kind must be bed or spoken') from exc


def validate_unique_sources(sources):
    seen = set()
    for source in sources:
        if source.source_id in seen:
            raise RadioError(400, 'duplicate_source', f'duplicate source {source.source_id}')
        seen.add(source.source_id)


def require_spoken_source(sources, source_id):
    require_id(source_id, 'source_id')
    for source in sources:
        if source.source_id == source_id and source.kind == SourceKind.SPOKEN:
            return source
    raise RadioError(400, 'unknown_spoken_source', f'{source_id} is not a spoken source in this program')
