"""Story-to-hand-drawn video feature.

This package is intentionally self-contained so it can be developed without
touching the main sermon editor. The host application only delegates the
``/story`` page and ``/api/story/*`` routes to :mod:`router`.
"""

from .store import ROOT, STORY_DIR

__all__ = ["ROOT", "STORY_DIR"]
