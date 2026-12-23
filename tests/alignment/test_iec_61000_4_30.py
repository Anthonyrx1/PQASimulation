import numpy as np

from pqa.domain.results import ChannelId, EventKind, EventStatus, QualityFlags
from pqa.domain.signal import SampleBlock
from pqa.engine_bridge.native_engine import NativeEngine


FS = 6000.0
FUNDAMENTAL = 60.0
U_DIN = 120.0


def make_engine():
    return NativeEngine({
        "nominal_frequency_hz": FUNDAMENTAL,
        "u_din": U_DIN,
        "nominal_current": 10.0,
        "sample_rate": FS,
        "block_size": 100,
        "h_max": 50,
        "output_capacity": 1000,
        "tracking_minimum_amplitude": 12.0,
        "enabled_analyzers": [
            "VOLTS_AMPS_HERTZ",
            "HARMONICS",
            "UNBALANCE",
            "VOLTAGE_EVENTS",
            "POWER_ENERGY",
        ],
        "thresholds": {
            "dip_fraction": 0.90,
            "swell_fraction": 1.10,
            "interruption_fraction": 0.10,
            "hysteresis_fraction": 0.02,
        },
    })


def constant_block(value, first_index, size=100):
    values = np.full(size, value, dtype=np.float64)
    zero = np.zeros(size, dtype=np.float64)
    return SampleBlock(
        voltage_l1=values,
        voltage_l2=values,
        voltage_l3=values,
        current_l1=zero,
        current_l2=zero,
        current_l3=zero,
        sample_rate=FS,
        first_sample_index=first_index,
        session_start_time=1234.0,
    )


def sine_block(r1, r2, r3, first_index, size=100):
    n = np.arange(first_index, first_index + size, dtype=np.float64)
    t = n / FS
    omega = 2 * np.pi * FUNDAMENTAL
    l1 = np.sqrt(2) * r1 * np.sin(omega * t)
    l2 = np.sqrt(2) * r2 * np.sin(omega * t - 2 * np.pi / 3)
    l3 = np.sqrt(2) * r3 * np.sin(omega * t + 2 * np.pi / 3)
    zero = np.zeros(size, dtype=np.float64)
    return SampleBlock(
        voltage_l1=l1,
        voltage_l2=l2,
        voltage_l3=l3,
        current_l1=zero,
        current_l2=zero,
        current_l3=zero,
        sample_rate=FS,
        first_sample_index=first_index,
        session_start_time=1234.0,
    )


def test_half_cycle_refresh_and_exact_dip_boundary():
    engine = make_engine()
    exact = engine.process(constant_block(108.0, 0))
    assert exact.events == ()

    engine.reset()
    engine.process(sine_block(107.0, 120.0, 120.0, 0))
    dip = engine.flush()
    assert len(dip.events) == 1
    event = dip.events[0]
    assert event.kind is EventKind.DIP
    assert event.affected_channels == (ChannelId.L1,)
    assert event.start_sample_index == 0


def test_exact_swell_boundary_and_above_boundary():
    engine = make_engine()
    exact = engine.process(constant_block(132.0, 0))
    assert exact.events == ()

    engine.reset()
    engine.process(constant_block(132.1, 0))
    swell = engine.flush()
    assert len(swell.events) == 1
    assert swell.events[0].kind is EventKind.SWELL
    assert swell.events[0].affected_channels == (
        ChannelId.L1,
        ChannelId.L2,
        ChannelId.L3,
    )


def test_multi_phase_dip_and_all_phase_interruption():
    engine = make_engine()
    engine.process(sine_block(107.0, 120.0, 120.0, 0))
    dip = engine.flush()
    assert len(dip.events) == 1
    assert dip.events[0].kind is EventKind.DIP
    assert len(dip.events[0].affected_channels) == 1

    engine.reset()
    engine.process(sine_block(11.0, 11.0, 11.0, 0))
    interruption = engine.flush()
    assert len(interruption.events) == 1
    assert interruption.events[0].kind is EventKind.INTERRUPTION
    assert len(interruption.events[0].affected_channels) == 3


def test_dip_hysteresis_recovery_and_swell_hysteresis_recovery():
    engine = make_engine()
    opened = engine.process(sine_block(107.0, 107.0, 107.0, 0))
    assert len(opened.events) == 0

    recovered = engine.process(sine_block(111.0, 111.0, 111.0, 100))
    all_events = recovered.events
    if not all_events:
        recovered = engine.process(sine_block(111.0, 111.0, 111.0, 200))
        all_events = recovered.events
    assert len(all_events) == 1
    assert all_events[0].status is EventStatus.CLOSED
    assert all_events[0].end_sample_index is not None

    engine.reset()
    engine.process(constant_block(132.1, 0))
    recovered_swell = engine.process(constant_block(129.0, 100))
    if not recovered_swell.events:
        recovered_swell = engine.process(constant_block(129.0, 200))
    assert len(recovered_swell.events) == 1
    assert recovered_swell.events[0].kind is EventKind.SWELL
    assert recovered_swell.events[0].status is EventStatus.CLOSED


def test_sample_index_discontinuity_flag():
    engine = make_engine()
    engine.process(constant_block(120.0, 0))
    gap = engine.process(constant_block(120.0, 200))
    assert gap.flags & QualityFlags.DISCONTINUITY


def test_flush_emits_incomplete_open_event():
    engine = make_engine()
    engine.process(sine_block(107.0, 120.0, 120.0, 0))
    flushed = engine.flush()
    assert len(flushed.events) == 1
    event = flushed.events[0]
    assert event.status is EventStatus.INCOMPLETE
    assert event.flags & QualityFlags.INCOMPLETE
    assert event.end_sample_index is None
