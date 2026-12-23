import numpy as np
import pytest

from pqa.domain.results import (
    AnalyzerId,
    ChannelId,
    QualityFlags,
    QuantityId,
)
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
    })


def make_block(l1, first_index=0):
    size = len(l1)
    zero = np.zeros(size, dtype=np.float64)
    return SampleBlock(
        voltage_l1=np.asarray(l1, dtype=np.float64),
        voltage_l2=zero,
        voltage_l3=zero,
        current_l1=zero,
        current_l2=zero,
        current_l3=zero,
        sample_rate=FS,
        first_sample_index=first_index,
        session_start_time=1234.0,
    )


def records(batch, quantity):
    return [
        record
        for record in batch.records
        if record.analyzer is AnalyzerId.HARMONICS
        and record.quantity is quantity
    ]


def test_three_bin_harmonic_extraction_and_thd():
    n = np.arange(1000, dtype=np.float64)
    t = n / FS
    fundamental = np.sqrt(2) * 120 * np.sin(2 * np.pi * 60 * t)
    fifth = np.sqrt(2) * 12 * np.sin(2 * np.pi * 300 * t)
    l1 = fundamental + fifth

    batch = make_engine().process(make_block(l1))
    magnitudes = {
        record.harmonic_order: record.value
        for record in records(batch, QuantityId.HARMONIC_MAGNITUDE)
    }
    # Existing native output is peak-scaled; analytical RMS is 120 V / 12 V.
    assert magnitudes[1] == pytest.approx(
        120.0 * np.sqrt(2),
        rel=1.0e-3,
        abs=2.0e-3,
    )
    assert magnitudes[5] == pytest.approx(
        12.0 * np.sqrt(2),
        rel=2.0e-2,
        abs=2.0e-1,
    )
    thd = records(batch, QuantityId.THD)[0]
    assert thd.channel is ChannelId.L1
    assert thd.value == pytest.approx(0.10, rel=2.0e-2, abs=2.0e-3)

    # The implementation uses bins center-1, center, center+1.
    # This assertion independently computes those bins rather than claiming subgrouping.
    spectrum = np.fft.fft(l1)
    bin_width = FS / len(l1)
    center = round(5 * FUNDAMENTAL / bin_width)
    extracted_magnitude = 0.0
    for offset in (-1, 0, 1):
        index = center + offset
        if 0 <= index < len(spectrum):
            scale = 1.0 if index == 0 or (
                len(spectrum) % 2 == 0 and index == len(spectrum) // 2
            ) else 2.0
            magnitude = scale * abs(spectrum[index]) / len(spectrum)
            extracted_magnitude += magnitude * magnitude
    extracted_magnitude = np.sqrt(extracted_magnitude)
    assert magnitudes[5] == pytest.approx(extracted_magnitude, abs=2.0e-2)


@pytest.mark.parametrize("h_max", [1, 2, 5, 50])
def test_harmonic_order_handling_and_h_max_window(h_max):
    n = np.arange(1000, dtype=np.float64)
    t = n / FS
    l1 = np.sqrt(2) * 120 * np.sin(2 * np.pi * 60 * t)
    if h_max >= 5:
        l1 += np.sqrt(2) * 6 * np.sin(2 * np.pi * 300 * t)
    batch = make_engine(h_max=h_max).process(make_block(l1))
    magnitudes = records(batch, QuantityId.HARMONIC_MAGNITUDE)
    orders = {record.harmonic_order for record in magnitudes}
    assert 1 in orders
    assert all(order <= h_max for order in orders)
    if h_max < 5:
        assert 5 not in orders


def test_h_max_nyquist_enforcement():
    native = make_engine()
    # 50 * 60 Hz is exactly the Nyquist limit and is accepted.
    assert native is not None
    with pytest.raises(ValueError, match="h_max must not exceed 50"):
        NativeEngine({
            "nominal_frequency_hz": 60.0,
            "u_din": 120.0,
            "nominal_current": 10.0,
            "sample_rate": 6000.0,
            "block_size": 1000,
            "h_max": 51,
            "output_capacity": 1000,
            "tracking_minimum_amplitude": 12.0,
        })
