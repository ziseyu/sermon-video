"""Clean illustrated motion-video feature.

Self-contained Remotion + AI-image workflow. The host application only needs
to delegate ``/illustrated`` and ``/api/illustrated/*`` to :mod:`router`.
"""

from .store import ROOT, STORY_DIR

__all__ = ["ROOT", "STORY_DIR"]
