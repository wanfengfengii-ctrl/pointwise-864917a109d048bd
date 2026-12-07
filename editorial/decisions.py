from dataclasses import asdict

from editorial.eligibility import inspect_target_airtime
from editorial.ledger import WithdrawalLedger
from editorial.receipts import make_receipt, render_record
from editorial.requests import WithdrawalRequest, WithdrawalStatus, require_same_request
from program.catalog import ProgramCatalog
from program.sources import require_spoken_source
from radio_contract import RadioError
from radio_db import transaction


def withdraw(connection, *, program_id, request_id, target, checkpoint=None):
    request = WithdrawalRequest(program_id, request_id, target)
    ledger = WithdrawalLedger(connection)
    preliminary = None
    with transaction(connection):
        existing = ledger.find_request(request_id)
        if existing is None:
            program = ProgramCatalog(connection).get_frozen(program_id)
            require_spoken_source(program.timeline.sources, target)
            preliminary = inspect_target_airtime(connection, request)
        else:
            require_same_request(existing.request, request)
            if existing.status != WithdrawalStatus.PENDING:
                return render_record(existing)

    details = asdict(request)
    if checkpoint is not None and preliminary is not None:
        checkpoint('withdraw_observed', {**details, 'hits': preliminary.hits})

    with transaction(connection, write=True):
        current = ledger.find_request(request_id)
        if current is None:
            ledger.register_pending(request)
        else:
            require_same_request(current.request, request)
            if current.status != WithdrawalStatus.PENDING:
                return render_record(current)

    if checkpoint is not None:
        checkpoint('withdraw_registered', details)
    return settle_withdrawal(connection, request, preliminary=preliminary)


def settle_withdrawal(connection, request, *, preliminary=None):
    ledger = WithdrawalLedger(connection)
    with transaction(connection, write=True):
        current = ledger.find_request(request.request_id)
        if current is None:
            raise RadioError(404, 'withdrawal_not_found')
        require_same_request(current.request, request)
        if current.status != WithdrawalStatus.PENDING:
            return render_record(current)

        # Positive evidence is permanent. A negative observation needs a fresh
        # read under the same writer reservation used by first playback.
        evidence = preliminary
        if evidence is None or not evidence.hits:
            evidence = inspect_target_airtime(connection, request)
        status = WithdrawalStatus.REJECTED if evidence.hits else WithdrawalStatus.SUCCESS
        receipt = asdict(make_receipt(request, status, evidence.hits))
        return render_record(ledger.settle(request, status, receipt))
