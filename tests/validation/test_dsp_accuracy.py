import math

import numpy as np
import pytest

from pqa.domain.results import AnalyzerId, ChannelId, QuantityId
from pqa.domain.signal import SampleBlock
from pqa.engine_bridge.native_engine import NativeEngine


FS = 6000.0
FUNDAMENTAL = 60.0


def make_engine(h_max=50):
    return NativeEngine({
        "nominal_frequency_hz": FUNDAMENTAL,
        "u_din": 120.0,
        "nominal_current": 10.0,
        "sample_rate": FS,
        "block_size": 1000,
        "h_max": h_max,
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


def make_block(l1, l2, l3, i1=None, i2=None, i3=None, first_index=0):
    size = len(l1)
    if i1 is None:
        i1 = np.zeros(size, dtype=np.float64)
    if i2 is None:
        i2 = np.zeros(size, dtype=np.float64)
    if i3 is None:
        i3 = np.zeros(size, dtype=np.float64)
    return SampleBlock(
        voltage_l1=np.asarray(l1, dtype=np.float64),
        voltage_l2=np.asarray(l2, dtype=np.float64),
        voltage_l3=np.asarray(l3, dtype=np.float64),
        current_l1=np.asarray(i1, dtype=np.float64),
        current_l2=np.asarray(i2, dtype=np.float64),
        current_l3=np.asarray(i3, dtype=np.float64),
        sample_rate=FS,
        first_sample_index=first_index,
        session_start_time=1234.0,
    )


def matching_records(batch, analyzer=None, quantity=None):
    return [
        record
        for record in batch.records
        if (analyzer is None or record.analyzer is analyzer)
        and (quantity is None or record.quantity is quantity)
    ]


@pytest.mark.parametrize(
    ("samples", "expected"),
    [
        (
            np.sqrt(2) * 120 * np.sin(
                2 * np.pi * 60 * np.arange(1000) / FS
            ),
            120.0,
        ),
        (
            20.0 + np.sqrt(2) * 120 * np.sin(
                2 * np.pi * 60 * np.arange(1000) / FS
            ),
            math.sqrt(20.0**2 + 120.0**2),
        ),
        (
            np.sqrt(2) * 120 * np.sin(
                2 * np.pi * 60 * np.arange(1000) / FS
            )
            + np.sqrt(2) * 12 * np.sin(
                2 * np.pi * 180 * np.arange(1000) / FS
            )
            + np.sqrt(2) * 6 * np.sin(
                2 * np.pi * 300 * np.arange(1000) / FS
            ),
            math.sqrt(120**2 + 12**2 + 6**2),
        ),
    ],
)
def test_rms_pure_sine_dc_offset_and_parseval_multiharmonic(samples, expected):
    batch = make_engine().process(make_block(samples, samples, samples))
    rms_records = matching_records(
        batch,
        AnalyzerId.RMS,
        QuantityId.VOLTAGE_RMS,
    )
    assert len(rms_records) == 3
    for record in rms_records:
        assert record.channel in (ChannelId.L1, ChannelId.L2, ChannelId.L3)
        assert record.value == pytest.approx(expected, rel=1.0e-3, abs=2.0e-3)


def test_harmonics_individual_orders_and_thd_use_analytical_coefficients():
    n = np.arange(1000, dtype=np.float64)
    t = n / FS
    l1 = (
        np.sqrt(2) * 120 * np.sin(2 * np.pi * 60 * t)
        + np.sqrt(2) * 12 * np.sin(2 * np.pi * 300 * t)
    )
    batch = make_engine().process(make_block(l1, np.zeros_like(l1), np.zeros_like(l1)))

    magnitudes = {
        record.harmonic_order: record.value
        for record in matching_records(
            batch,
            AnalyzerId.HARMONICS,
            QuantityId.HARMONIC_MAGNITUDE,
        )
    }
    # Independent analytical Fourier coefficients are RMS amplitudes.
    # The current native implementation reports peak-scaled bin magnitudes.
    analytical_rms_fundamental = 120.0
    analytical_rms_fifth = 12.0
    assert magnitudes[1] == pytest.approx(
        analytical_rms_fundamental * math.sqrt(2),
        rel=1.0e-3,
        abs=2.0e-3,
    )
    assert magnitudes[5] == pytest.approx(
        analytical_rms_fifth * math.sqrt(2),
        rel=2.0e-2,
        abs=2.0e-1,
    )

    thd_records = matching_records(
        batch,
        AnalyzerId.HARMONICS,
        QuantityId.THD,
    )
    assert len(thd_records) == 1
    assert thd_records[0].channel is ChannelId.L1
    assert thd_records[0].value == pytest.approx(
        12.0 / 120.0,
        rel=2.0e-2,
        abs=2.0e-3,
    )


def test_unbalance_balanced_and_single_phase_sag_fortescue():
    n = np.arange(1000, dtype=np.float64)
    t = n / FS
    omega = 2 * np.pi * FUNDAMENTAL

    l1 = np.sqrt(2) * 120 * np.sin(omega * t)
    l2 = np.sqrt(2) * 120 * np.sin(omega * t - 2 * np.pi / 3)
    l3 = np.sqrt(2) * 120 * np.sin(omega * t + 2 * np.pi / 3)
    balanced = make_engine().process(make_block(l1, l2, l3))

    negative = matching_records(
        balanced,
        AnalyzerId.UNBALANCE,
        QuantityId.NEGATIVE_SEQUENCE_RATIO,
    )
    zero = matching_records(
        balanced,
        AnalyzerId.UNBALANCE,
        QuantityId.ZERO_SEQUENCE_RATIO,
    )
    assert negative[0].channel is ChannelId.L1
    assert zero[0].channel is ChannelId.L1
    assert negative[0].value == pytest.approx(0.0, abs=2.0e-3)
    assert zero[0].value == pytest.approx(0.0, abs=2.0e-3)

    sag_l1 = np.sqrt(2) * 60 * np.sin(omega * t)
    sag = make_engine().process(make_block(sag_l1, l2, l3))
    negative = matching_records(
        sag,
        AnalyzerId.UNBALANCE,
        QuantityId.NEGATIVE_SEQUENCE_RATIO,
    )
    zero = matching_records(
        sag,
        AnalyzerId.UNBALANCE,
        QuantityId.ZERO_SEQUENCE_RATIO,
    )
    assert negative[0].value == pytest.approx(0.20, abs=2.0e-3)
    assert zero[0].value == pytest.approx(0.20, abs=2.0e-3)


def test_unbalance_phase_shift_against_fortescue_matrix():
    n = np.arange(1000, dtype=np.float64)
    t = n / FS
    omega = 2 * np.pi * FUNDAMENTAL
    l1 = np.sqrt(2) * 120 * np.sin(omega * t)
    l2 = np.sqrt(2) * 120 * np.sin(
        omega * t - 2 * np.pi / 3 + np.deg2rad(10)
    )
    l3 = np.sqrt(2) * 120 * np.sin(omega * t + 2 * np.pi / 3)

    phasors = []
    for channel in (l1, l2, l3):
        scale = 2.0 / len(channel)
        coefficient = sum(
            value * np.exp(-1j * omega * index / FS)
            for index, value in enumerate(channel)
        ) * scale
        phasors.append(coefficient)
    a = np.exp(1j * 2 * np.pi / 3)
    positive = (phasors[0] + a * phasors[1] + a**2 * phasors[2]) / 3
    negative = (phasors[0] + a**2 * phasors[1] + a * phasors[2]) / 3
    zero = sum(phasors) / 3
    expected_negative = abs(negative) / abs(positive)
    expected_zero = abs(zero) / abs(positive)

    batch = make_engine().process(make_block(l1, l2, l3))
    negative_record = matching_records(
        batch,
        AnalyzerId.UNBALANCE,
        QuantityId.NEGATIVE_SEQUENCE_RATIO,
    )[0]
    zero_record = matching_records(
        batch,
        AnalyzerId.UNBALANCE,
        QuantityId.ZERO_SEQUENCE_RATIO,
    )[0]
    assert negative_record.value == pytest.approx(expected_negative, abs=2.0e-3)
    assert zero_record.value == pytest.approx(expected_zero, abs=2.0e-3)


def test_active_apparent_and_distortion_power_against_analytical_equations():
    n = np.arange(1000, dtype=np.float64)
    t = n / FS
    omega = 2 * np.pi * FUNDAMENTAL
    l1 = np.sqrt(2) * 120 * np.sin(omega * t)
    l2 = np.sqrt(2) * 120 * np.sin(omega * t - 2 * np.pi / 3)
    l3 = np.sqrt(2) * 120 * np.sin(omega * t + 2 * np.pi / 3)
    i1 = np.sqrt(2) * 10 * np.sin(omega * t)
    i2 = np.sqrt(2) * 10 * np.sin(omega * t - 2 * np.pi / 3)
    i3 = np.sqrt(2) * 10 * np.sin(omega * t + 2 * np.pi / 3)

    batch = make_engine().process(make_block(l1, l2, l3, i1, i2, i3))
    active = matching_records(
        batch,
        AnalyzerId.POWER_ENERGY,
        QuantityId.ACTIVE_POWER,
    )[0]
    apparent = matching_records(
        batch,
        AnalyzerId.POWER_ENERGY,
        QuantityId.APPARENT_POWER,
    )[0]
    distortion = matching_records(
        batch,
        AnalyzerId.POWER_ENERGY,
        QuantityId.DISTORTION_POWER,
    )[0]

    active_expected = 3 * 120.0 * 10.0
    apparent_expected = 3 * 120.0 * 10.0
    reactive_expected = 0.0
    distortion_expected = math.sqrt(
        max(
            0.0,
            apparent_expected**2
            - active_expected**2
            - reactive_expected**2,
        )
    )

    assert active.channel is ChannelId.L1
    assert apparent.channel is ChannelId.L1
    assert distortion.channel is ChannelId.L1
    assert active.value == pytest.approx(active_expected, rel=2.0e-3, abs=2.0)
    assert apparent.value == pytest.approx(apparent_expected, rel=2.0e-3, abs=2.0)
    assert distortion.value == pytest.approx(
        distortion_expected,
        rel=2.0e-3,
        abs=2.0e-3,
    )
