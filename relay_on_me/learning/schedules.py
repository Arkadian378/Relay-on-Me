"""Optional linear schedules indexed by cumulative joint training steps."""
from dataclasses import dataclass, replace
import math


@dataclass(frozen=True)
class Annealing:
    start: int
    end: int
    lr_end: float | None = None
    entropy_end: float | None = None

    def __post_init__(self):
        if type(self.start) is not int or type(self.end) is not int or not 0 <= self.start < self.end:
            raise ValueError("Expected 0 <= schedule start < end in training steps")
        if self.lr_end is None and self.entropy_end is None:
            raise ValueError("Specify a final learning rate or entropy coefficient")
        if self.lr_end is not None and not 0 < self.lr_end < math.inf:
            raise ValueError("Expected a finite positive final learning rate")
        if self.entropy_end is not None and not 0 <= self.entropy_end < math.inf:
            raise ValueError("Expected a finite nonnegative final entropy coefficient")

    def at(self, cfg, steps):
        def interpolate(initial, final):
            if final is None or steps <= self.start:
                return initial
            if steps >= self.end:
                return final
            return initial + (final-initial)*(steps-self.start)/(self.end-self.start)
        return replace(cfg, lr=interpolate(cfg.lr, self.lr_end),
                       entropy=interpolate(cfg.entropy, self.entropy_end))
