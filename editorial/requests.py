from dataclasses import dataclass
from enum import StrEnum

from radio_contract import RadioError, require_id


class WithdrawalStatus(StrEnum):
    PENDING = 'pending'
    SUCCESS = 'success'
    REJECTED = 'rejected'


@dataclass(frozen=True)
class WithdrawalRequest:
    program_id: str
    request_id: str
    target: str

    def __post_init__(self):
        require_id(self.program_id, 'program_id')
        require_id(self.request_id, 'request_id')
        require_id(self.target, 'target')


def require_same_request(original, submitted):
    if original != submitted:
        raise RadioError(409, 'request_conflict', 'this withdrawal number belongs to another request')
