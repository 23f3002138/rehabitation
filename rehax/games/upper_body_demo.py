"""Example upper-body game: a shoulder-flexion rep counter.

The patient raises the right arm; the game counts a rep each time the wrist
rises above shoulder level and comes back down. It only ever looks at UPPER +
CORE joints, so lower-body data — though captured and recorded — has no effect
here. That is the 'track everything, render only what's relevant' rule in code.
"""
from __future__ import annotations

import logging

from rehax.common import BodyRegion, Joint, JointSample, SkeletonFrame
from .base import BaseGame

log = logging.getLogger(__name__)


class ShoulderFlexionGame(BaseGame):
    regions = (BodyRegion.CORE, BodyRegion.UPPER)
    render_confidence = 0.5

    def __init__(self, *args, **kw) -> None:
        super().__init__(*args, **kw)
        self.reps = 0
        self._arm_up = False  # simple two-state rep detector

    def on_update(self, active: dict[Joint, JointSample], frame: SkeletonFrame) -> None:
        wrist = active.get(Joint.WRIST_RIGHT)
        shoulder = active.get(Joint.SHOULDER_RIGHT)
        if wrist is None or shoulder is None:
            return  # not enough confident signal this frame -> don't react

        raised = wrist.y >= shoulder.y            # wrist at/above shoulder
        if raised and not self._arm_up:
            self._arm_up = True
        elif not raised and self._arm_up:
            self._arm_up = False
            self.reps += 1
            log.info("rep %d complete", self.reps)

        # Real game would move an avatar / spawn a target here.


if __name__ == "__main__":
    from rehax.common.bus import TcpBus
    logging.basicConfig(level=logging.INFO)
    ShoulderFlexionGame(TcpBus()).run()
