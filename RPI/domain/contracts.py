from abc import ABC, abstractmethod
from typing import Protocol

from .cube import Cube
from .moves import MoveSequence


class MovePlanner(ABC):
    """A state-only algorithm that produces logical moves without executing them."""

    @abstractmethod
    def plan(self, cube: Cube) -> MoveSequence:
        raise NotImplementedError


class CubeTransformer(Protocol):
    """Structural interface, implemented by MoveSequence and LogicalPlan."""

    def transform(self, cube: Cube) -> Cube:
        ...
