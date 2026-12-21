"""State v2 Scout decisions. Inputs are local masks, shutter history and received ACKs."""
from .policy import SCOUT_ACTIONS

HOLD, ADVANCE, CAPTURE, RETURN = map(SCOUT_ACTIONS.index, ("hold", "advance", "capture", "return"))
IDLE_COST = .75
MAX_IDLE = 2


class ScoutRules:
    """One instance per episode. Restrict only legal actions before policy sampling."""
    def __init__(self):
        self.idle = 0

    def restrict(self, decision, pending):
        mask = decision.mask
        if not pending and self.idle >= MAX_IDLE and (mask[ADVANCE] or mask[CAPTURE]):
            mask[HOLD] = False

    def record(self, action, mask, pending):
        """Return the individual Scout cost for the executed decision."""
        idle = action == HOLD and not pending and (mask[ADVANCE] or mask[CAPTURE])
        self.idle = self.idle + 1 if idle else 0
        return IDLE_COST if idle else 0.
