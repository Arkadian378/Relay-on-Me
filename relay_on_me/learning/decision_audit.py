"""Audit decisions separately from controller-imposed actions in recorded missions."""
from relay_on_me.inspection02.policy import RELAY_ACTIONS, SCOUT_ACTIONS
from relay_on_me.inspection02.state3 import RELAY_V3, SUPPORT

TIMES = ("ready_s", "granted_s", "accepted_s", "arrived_s")


def audit(row, version):
    """Use the original masks, including in the two intervention arms."""
    coordination = row["coordination"] if version == 3 else None
    relay_size = len(RELAY_V3 if coordination else RELAY_ACTIONS)
    if not len(row["actions"]) == len(row["masks"]) == row["steps"]:
        raise ValueError("Missing action or decision mask")
    optional = forced = available = scout_choices = scout_holds = 0
    first = None
    for t, ((scout, relay), (a, b)) in enumerate(zip(row["actions"], row["masks"])):
        for action, mask, width in ((scout, a, len(SCOUT_ACTIONS)), (relay, b, relay_size)):
            if (type(mask) is not int or not 0 < mask < (1 << width)
                    or type(action) is not int or not 0 <= action < width
                    or not mask & (1 << action)):
                raise ValueError("Illegal recorded decision")
        scout_choices += a.bit_count() > 1
        scout_holds += scout == 0 and a.bit_count() > 1
        available += bool(b & (1 << SUPPORT)) and b.bit_count() > 1
        if relay == SUPPORT:
            if b.bit_count() == 1:
                forced += 1
            else:
                optional += 1
                if first is None:
                    first = t
    if row["method"].endswith("-restricted") and optional:
        raise ValueError("Restricted run selected discretionary support")
    if row["method"].endswith("-parked") and any(b for _, b in row["actions"]):
        raise ValueError("Parked Relay received movement commands")
    result = dict(scout_choices=scout_choices, scout_optional_holds=scout_holds)
    if coordination is None:
        return result
    if coordination["support_steps"] != optional + forced:
        raise ValueError("Support totals disagree with actions")
    previous = 0 if coordination["crossing"] else None
    for key in TIMES:
        value = coordination[key]
        if value is not None and (previous is None or not previous <= value <= row["elapsed_s"]):
            raise ValueError("Inconsistent sequence of handoff events")
        previous = value
    ready = coordination["ready_s"]
    if ready is not None and (first is None or first >= ready):
        raise ValueError("Staging requires a preceding support choice")
    return dict(result, support_opportunities=available, optional_support=optional,
                forced_support=forced, first_support_s=first, crossing=coordination["crossing"],
                **{k: coordination[k] for k in TIMES})
