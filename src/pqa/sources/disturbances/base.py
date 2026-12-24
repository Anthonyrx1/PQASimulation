from abc import ABC, abstractmethod
from collections.abc import Sequence

import numpy as np


class Disturbance(ABC):
    """Stateless voltage disturbance contract used by WaveformGenerator."""

    @abstractmethod
    def apply(
        self,
        n: np.ndarray,
        sample_rate: float,
        fundamental_frequency_hz: float,
        fundamental_voltage_rms: float,
        fundamental_phase_offsets_deg: Sequence[float],
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Return L1/L2/L3 voltage additions for the global sample indices."""


class CurrentDisturbance(ABC):
    """Stateless current disturbance contract."""

    @abstractmethod
    def apply(
        self,
        n: np.ndarray,
        sample_rate: float,
        fundamental_frequency_hz: float,
        nominal_current_rms: float,
        fundamental_phase_offsets_deg: Sequence[float],
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Return L1/L2/L3 current additions for global sample indices."""