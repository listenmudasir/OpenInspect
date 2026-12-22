"""Backend contract for reference-guided spatial inspection."""

from collections.abc import Mapping, Sequence
from typing import Protocol

import numpy as np


class InspectionBackend(Protocol):
    """Produce named, finite response maps for one inspection image."""

    @property
    def info(self) -> Mapping[str, object]: ...

    def prepare(
        self,
        references: Sequence[np.ndarray],
        normal: str = "",
        defect: str = "",
    ) -> object: ...

    def maps(self, image: np.ndarray) -> Mapping[str, np.ndarray]: ...
