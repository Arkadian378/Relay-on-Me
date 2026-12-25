"""Scout decisions using local masks, shutter history and received ACKs."""
from .policy import SCOUT_ACTIONS

HOLD, ADVANCE, CAPTURE, RETURN = map(SCOUT_ACTIONS.index, ("hold", "advance", "capture", "return"))
IDLE_COST = .75
MAX_IDLE = 2
REVERSAL_COST = 1.
ACK_WINDOW_S = 8


class ScoutRules:
    """One instance per episode. Restrict only legal actions before policy sampling."""
    def __init__(self, *, guards=True, require_progress=False):
        self.guards = guards
        self.require_progress = require_progress
        self.idle = 0
        self.direction = None
        self.window = 0

    def restrict(self, decision, pending):
        mask = decision.mask
        if pending and self.window:
            # The last feature is +1 for shutter ready, -1 for a local ACK wait
            # opportunity and zero while travelling. The shutter uses the first second.
            decision.observation[-1] = -1.
            if self.window < ACK_WINDOW_S - 1:
                # The actor selected the bounded wait option on the previous decision.
                mask[1:] = False
        elif pending and any(mask[1:]):
            # Once the option expires or the Scout departs, move or take the next photo.
            mask[HOLD] = False
        if not self.guards:
            return
        # Vision v4 removes idle from the distribution before sampling. The same
        # mask travels with each transition for the PPO probability ratio.
        if (not pending and (self.require_progress or self.idle >= MAX_IDLE)
                and (mask[ADVANCE] or mask[CAPTURE])):
            mask[HOLD] = False
        # An early retreat is possible while leaving a panel. Once the Scout
        # commits to the next inspection, do not reverse again before that shot.
        if self.direction == ADVANCE and (mask[ADVANCE] or mask[CAPTURE]):
            mask[RETURN] = False

    def record(self, action, mask, pending):
        """Return the individual Scout cost for the executed decision."""
        idle = action == HOLD and not pending and (mask[ADVANCE] or mask[CAPTURE])
        self.idle = self.idle + 1 if idle else 0
        cost = IDLE_COST if idle else 0.
        if action == CAPTURE:
            self.direction = None
            self.window = ACK_WINDOW_S - 1
        elif action == HOLD:
            self.window = max(0, self.window - 1) if pending else 0
        elif action in (ADVANCE, RETURN):
            self.window = 0
            # A received ACK or arrival home can end a retreat automatically.
            if self.direction == RETURN and action == ADVANCE and mask[RETURN] and pending:
                cost += REVERSAL_COST
            self.direction = action
        return cost if self.guards else 0.
