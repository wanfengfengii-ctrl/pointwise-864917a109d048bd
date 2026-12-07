from handover.store import HandoverStore
from radio_contract import RadioError, require_id


def read(connection, *, handover_id):
    require_id(handover_id, 'handover_id')
    report = HandoverStore(connection).get_issued(handover_id)
    if report is None:
        raise RadioError(404, 'handover_not_found')
    return report
