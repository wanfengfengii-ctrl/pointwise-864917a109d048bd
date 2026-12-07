from dataclasses import asdict, dataclass

from editorial.ledger import WithdrawalLedger
from editorial.requests import WithdrawalStatus
from radio_contract import OUTPUTS, RadioError, require_id


@dataclass(frozen=True)
class WithdrawalReceipt:
    program_id: str
    request_id: str
    target: str
    status: WithdrawalStatus
    receipt: dict | None


def make_receipt(request, status, hits=()):
    if status == WithdrawalStatus.SUCCESS:
        receipt = {'status': status, 'outputs': list(OUTPUTS)}
    elif status == WithdrawalStatus.REJECTED:
        receipt = {'status': status, 'reason': 'target_aired', 'evidence': [asdict(hit) for hit in hits]}
    else:
        receipt = None
    return WithdrawalReceipt(request.program_id, request.request_id, request.target, status, receipt)


def render_record(record):
    if record.receipt is not None:
        return record.receipt
    return asdict(make_receipt(record.request, WithdrawalStatus.PENDING))


def query(connection, *, program_id, request_id):
    require_id(program_id, 'program_id')
    require_id(request_id, 'request_id')
    record = WithdrawalLedger(connection).find_request(request_id)
    if record is None or record.request.program_id != program_id:
        raise RadioError(404, 'withdrawal_not_found')
    return render_record(record)


def read_visible_receipts(connection, program_id):
    records = WithdrawalLedger(connection).list_for_program(program_id)
    return tuple(render_record(record) for record in records)
