import numpy as np
import pytest

from pqa.domain.signal import SampleBlock
from pqa.engine_bridge.native_engine import NativeEngine


pytest.importorskip("pqa._native")


def make_block(first_index: int = 0) -> SampleBlock:
    n = np.arange(512, dtype=np.float64) + first_index
    t = n / 60000.0
    voltage = 120.0 * np.sqrt(2.0) * np.sin(2.0 * np.pi * 60.0 * t)
    current = 10.0 * np.sqrt(2.0) * np.sin(2.0 * np.pi * 60.0 * t)
    return SampleBlock(
        voltage_l1=voltage,
        voltage_l2=np.roll(voltage, 0),
        voltage_l3=np.roll(voltage, 0),
        current_l1=current,
        current_l2=current,
        current_l3=current,
        sample_rate=60000.0,
        first_sample_index=first_index,
        session_start_time=1234.0,
    )


def test_native_engine_process_and_flush_contract():
    engine = NativeEngine({
        "nominal_frequency_hz": 60.0,
        "u_din": 120.0,
        "nominal_current": 10.0,
        "sample_rate": 60000.0,
        "block_size": 512,
        "h_max": 50,
        "output_capacity": 1000,
        "tracking_minimum_amplitude": 12.0,
        "thresholds": {
            "dip_fraction": 0.90,
            "swell_fraction": 1.10,
            "interruption_fraction": 0.10,
            "hysteresis_fraction": 0.02,
        },
        "enabled_analyzers": [
            "VOLTS_AMPS_HERTZ",
            "FREQUENCY",
            "FLICKER",
        ],
        "flicker": {
            "pst_interval_seconds": 600.0,
            "plt_window_seconds": 7200.0,
            "nominal_voltage_v": 120.0,
            "nominal_frequency_hz": 60.0,
        },
    })
    batch = engine.process(make_block())
    assert batch.records
    assert batch.dropped_records >= 0
    flush_batch = engine.flush()
    assert flush_batch.records == ()