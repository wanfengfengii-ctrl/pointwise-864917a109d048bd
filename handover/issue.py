from handover.cut import capture_cut
from handover.reconcile import reconcile_cut
from handover.store import HandoverStore
from program.catalog import ProgramCatalog
from radio_contract import require_id


def issue(connection, *, program_id, request_id, checkpoint=None):
    require_id(program_id, 'program_id')
    require_id(request_id, 'request_id')
    store = HandoverStore(connection)
    previous = store.find_by_request(program_id, request_id)
    if previous is not None:
        return previous
    program = ProgramCatalog(connection).get_frozen(program_id)
    report = reconcile_cut(capture_cut(connection, program))
    issued = store.save_issued(report, request_id)
    if checkpoint is not None:
        checkpoint('handover_staged', {
            'program_id': program_id,
            'request_id': request_id,
            'handover_id': issued['handover_id'],
        })
    return issued
