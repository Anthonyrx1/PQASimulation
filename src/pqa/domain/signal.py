from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class SampleBlock:
    """An immutable, ownership-isolated block of three-phase samples."""

    voltage_l1: np.ndarray
    voltage_l2: np.ndarray
    voltage_l3: np.ndarray
    current_l1: np.ndarray
    current_l2: np.ndarray
    current_l3: np.ndarray
    sample_rate: float
    first_sample_index: int
    session_start_time: float
    neutral_current: np.ndarray | None = None

    def __post_init__(self) -> None:
        channels = (
            ("voltage_l1", self.voltage_l1),
            ("voltage_l2", self.voltage_l2),
            ("voltage_l3", self.voltage_l3),
            ("current_l1", self.current_l1),
            ("current_l2", self.current_l2),
            ("current_l3", self.current_l3),
        )

        if not np.isfinite(self.sample_rate) or self.sample_rate <= 0:
            raise ValueError("sample_rate must be positive and finite")
        if isinstance(self.first_sample_index, bool) or not isinstance(self.first_sample_index, (int, np.integer)):
            raise ValueError("first_sample_index must be an integer")
        if self.first_sample_index < 0:
            raise ValueError("first_sample_index must be non-negative")
        if not np.isfinite(self.session_start_time):
            raise ValueError("session_start_time must be finite")

        lengths: set[int] = set()
        for name, channel in channels:
            if not isinstance(channel, np.ndarray):
                raise TypeError(f"{name} must be a numpy array")
            if channel.dtype != np.dtype(np.float64):
                raise TypeError(f"{name} must use numpy.float64")
            if channel.ndim != 1:
                raise ValueError(f"{name} must be a one-dimensional array")
            if not channel.flags.c_contiguous:
                raise ValueError(f"{name} must be C-contiguous")
            if not np.all(np.isfinite(channel)):
                raise ValueError(f"{name} must contain only finite values")
            lengths.add(channel.size)

        if len(lengths) != 1:
            raise ValueError("all voltage and current channels must have the same length")

        block_size = lengths.pop()
        if block_size == 0:
            raise ValueError("SampleBlock channels must not be empty")

        if self.neutral_current is not None:
            neutral = self.neutral_current
            if not isinstance(neutral, np.ndarray):
                raise TypeError("neutral_current must be a numpy array")
            if neutral.dtype != np.dtype(np.float64):
                raise TypeError("neutral_current must use numpy.float64")
            if neutral.ndim != 1 or neutral.size != block_size:
                raise ValueError("neutral_current must be one-dimensional and match channel length")
            if not neutral.flags.c_contiguous:
                raise ValueError("neutral_current must be C-contiguous")
            if not np.all(np.isfinite(neutral)):
                raise ValueError("neutral_current must contain only finite values")

        for name, channel in channels:
            owned = np.array(channel, dtype=np.float64, copy=True, order="C")
            owned.setflags(write=False)
            object.__setattr__(self, name, owned)
        if self.neutral_current is not None:
            owned = np.array(self.neutral_current, dtype=np.float64, copy=True, order="C")
            owned.setflags(write=False)
            object.__setattr__(self, "neutral_current", owned)

    @property
    def block_size(self) -> int:
        return self.voltage_l1.size

    @property
    def l1_voltage(self) -> np.ndarray:
        return self.voltage_l1

    @property
    def l2_voltage(self) -> np.ndarray:
        return self.voltage_l2

    @property
    def l3_voltage(self) -> np.ndarray:
        return self.voltage_l3

    @property
    def l1_current(self) -> np.ndarray:
        return self.current_l1

    @property
    def l2_current(self) -> np.ndarray:
        return self.current_l2

    @property
    def l3_current(self) -> np.ndarray:
        return self.current_l3