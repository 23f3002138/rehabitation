"""BaseGame — the pattern every exercise game follows.

A game consumes only the merged `fused` stream and then does two deliberate
narrowings before it ever drives anything on screen:

  1. Region trim   — keep only the joints this exercise is about. An upper-body
                     game keeps UPPER (+CORE) and drops LOWER entirely, so a leg
                     that twitches off-camera can never move the game.
  2. Confidence gate — of the kept joints, use only those measured with high
                     enough confidence. A guessed/occluded joint is withheld,
                     which is what stops the avatar from 'hallucinating' motion.

Note this only limits what the game *reacts to*. The recorder still stores every
joint (upper and lower) for the doctor — capture and rendering are separate.
"""
from __future__ import annotations

import abc
import threading

from rehax.common import (
    BodyRegion, Joint, JointSample, MessageBus, SkeletonFrame, joints_in,
)


class BaseGame(abc.ABC):
    # Subclass declares the regions its exercise needs.
    regions: tuple[BodyRegion, ...] = (BodyRegion.CORE, BodyRegion.UPPER)
    # Joints below this confidence are not fed to game logic.
    render_confidence: float = 0.5

    def __init__(self, bus: MessageBus, *, subject_id: str | None = None) -> None:
        self.bus = bus
        self.subject_id = subject_id
        self._keep = joints_in(*self.regions)
        self._stop = threading.Event()

    def _on_fused(self, topic: str, message: dict) -> None:
        frame = SkeletonFrame.from_dict(message)
        if self.subject_id and frame.subject_id and frame.subject_id != self.subject_id:
            return
        relevant = frame.subset(self._keep)               # region trim
        active = relevant.confident_joints(self.render_confidence)  # confidence gate
        self.on_update(active, relevant)

    @abc.abstractmethod
    def on_update(self, active: dict[Joint, JointSample], frame: SkeletonFrame) -> None:
        """Drive game logic from `active` (relevant + confident joints only)."""

    def start(self) -> None:
        self.bus.subscribe("fused", self._on_fused)

    def run(self) -> None:
        """Block until stop() (or Ctrl-C). Real games run their render loop here."""
        self.start()
        try:
            while not self._stop.is_set():
                self._stop.wait(0.1)
        except KeyboardInterrupt:
            pass

    def stop(self) -> None:
        self._stop.set()
