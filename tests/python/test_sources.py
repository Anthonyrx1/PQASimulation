import numpy as np
import pytest

from pqa.domain.settings import HarmonicSettings, PQASettings, SamplingSettings, ScenarioSettings
from pqa.domain.signal import SampleBlock
from pqa.sources.disturbances.harmonics import HarmonicDisturbance
from pqa.sources.generator import WaveformGenerator


def make_settings(*, harmonic_ratio: float = 0.0, block_size: int = 1000) -> PQASettings:
    return PQASettings(
        sampling=SamplingSettings(sample_rate=6000.0, block_size=block_size),
        scenario=ScenarioSettings(
            fundamental_frequency_hz=60.0,
            voltage_rms_l_n=120.0,
            voltage_phase_offsets_deg=(0.0, -120.0, 120.0),
            current_rms=10.0,
            current_phase_offsets_deg=(0.0, -120.0, 120.0),
        ),
        disturbances=(
            HarmonicSettings(
                order=5,
                amplitude_ratio=harmonic_ratio,
                phase_deg=17.0,
                affected_channels=("L1", "L2", "L3"),
            ),
        ),
    )


def sine_rms(channel: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(channel))))


def fit_sine(channel: np.ndarray, frequency_hz: float, sample_rate: float):
    n = np.arange(channel.size, dtype=np.float64)
    angle = 2.0 * np.pi * frequency_hz * n / sample_rate
    cosine = 2.0 * np.mean(channel * np.cos(angle))  # coefficient for cos(wt)
    sine = 2.0 * np.mean(channel * np.sin(angle))    # coefficient for sin(wt)
    peak = float(np.hypot(cosine, sine))
    phase = float(np.arctan2(cosine, sine))
    return peak, phase


def test_fundamental_three_phase_voltage_and_independent_current():
    generator = WaveformGenerator(make_settings(harmonic_ratio=0.0, block_size=1000))
    block = generator.next_block()

    for channel in (
        block.voltage_l1,
        block.voltage_l2,
        block.voltage_l3,
    ):
        assert sine_rms(channel) == pytest.approx(120.0, abs=2e-3)

    _, l1_phase = fit_sine(block.voltage_l1, 60.0, 6000.0)
    _, l2_phase = fit_sine(block.voltage_l2, 60.0, 6000.0)
    _, l3_phase = fit_sine(block.voltage_l3, 60.0, 6000.0)
    assert np.degrees(l1_phase) == pytest.approx(0.0, abs=0.05)
    assert np.degrees(l2_phase) == pytest.approx(-120.0, abs=0.05)
    assert np.degrees(l3_phase) == pytest.approx(120.0, abs=0.05)

    for channel in (block.current_l1, block.current_l2, block.current_l3):
        assert sine_rms(channel) == pytest.approx(10.0, abs=2e-3)
    assert np.max(block.voltage_l1) <= 120.0 * np.sqrt(2.0) + 1e-12


def test_fifth_harmonic_negative_sequence_and_total_rms():
    settings = make_settings(harmonic_ratio=0.10, block_size=1000)
    block = WaveformGenerator(settings).next_block()

    fundamental_peak, fundamental_phase = fit_sine(
        block.voltage_l1, 60.0, 6000.0
    )
    harmonic_peak, harmonic_phase = fit_sine(
        block.voltage_l1, 300.0, 6000.0
    )
    assert fundamental_peak == pytest.approx(120.0 * np.sqrt(2.0), rel=2e-4)
    assert fundamental_phase == pytest.approx(0.0, abs=2e-3)
    assert harmonic_peak == pytest.approx(12.0 * np.sqrt(2.0), rel=2e-3)

    _, h1_phase = fit_sine(block.voltage_l1, 300.0, 6000.0)
    _, h2_phase = fit_sine(block.voltage_l2, 300.0, 6000.0)
    _, h3_phase = fit_sine(block.voltage_l3, 300.0, 6000.0)
    assert np.rad2deg(h1_phase) == pytest.approx(17.0, abs=0.5)
    assert np.rad2deg(h2_phase) == pytest.approx(137.0, abs=1.0)
    assert np.rad2deg(h3_phase) % 360.0 == pytest.approx(257.0, abs=1.0)

    assert sine_rms(block.voltage_l1) == pytest.approx(
        np.sqrt(120.0 ** 2 + 12.0 ** 2),
        rel=2e-3,
    )


def test_harmonic_can_affect_only_selected_channels():
    disturbance = HarmonicDisturbance(
        order=5,
        amplitude_ratio=0.1,
        phase_deg=0.0,
        affected_channels=("L2",),
    )
    n = np.arange(100, dtype=np.float64)
    l1, l2, l3 = disturbance.apply(
        n, 6000.0, 60.0, 120.0, (0.0, -120.0, 120.0)
    )
    assert np.count_nonzero(l1) == 0
    assert np.count_nonzero(l3) == 0
    assert np.count_nonzero(l2) > 0


def test_large_block_equals_consecutive_small_blocks():
    large_settings = make_settings(harmonic_ratio=0.10, block_size=1000)
    small_settings = make_settings(harmonic_ratio=0.10, block_size=100)
    large = WaveformGenerator(large_settings)
    small = WaveformGenerator(small_settings)

    large_block = large.next_block()
    small_blocks = [small.next_block() for _ in range(10)]

    for name in ("voltage_l1", "voltage_l2", "voltage_l3", "current_l1", "current_l2", "current_l3"):
        large_channel = getattr(large_block, name)
        small_channel = np.concatenate([getattr(block, name) for block in small_blocks])
        np.testing.assert_array_equal(large_channel, small_channel)


def test_repeated_generation_and_reset_are_deterministic():
    settings = make_settings(harmonic_ratio=0.10, block_size=100)
    first = WaveformGenerator(settings)
    repeated = WaveformGenerator(settings)

    first_a = first.next_block()
    first_b = first.next_block()
    repeated_a = repeated.next_block()
    repeated_b = repeated.next_block()
    np.testing.assert_array_equal(first_a.voltage_l1, repeated_a.voltage_l1)
    np.testing.assert_array_equal(first_b.voltage_l1, repeated_b.voltage_l1)

    first.reset()
    reset = first.next_block()
    np.testing.assert_array_equal(reset.voltage_l1, first_a.voltage_l1)
    assert reset.first_sample_index == 0


def test_sample_block_contract_and_defensive_ownership():
    block = WaveformGenerator(make_settings(block_size=100)).next_block()
    assert block.block_size == 100
    assert block.first_sample_index == 0
    assert block.sample_rate == 6000.0
    assert block.neutral_current is None
    assert block.voltage_l1.dtype == np.dtype(np.float64)
    assert block.voltage_l1.flags.c_contiguous
    assert not block.voltage_l1.flags.writeable

    for channel in (
        block.voltage_l1,
        block.voltage_l2,
        block.voltage_l3,
        block.current_l1,
        block.current_l2,
        block.current_l3,
    ):
        assert channel.size == block.block_size


def test_sample_block_rejects_invalid_channels():
    with pytest.raises(ValueError, match="same length"):
        SampleBlock(
            voltage_l1=np.ones(3, dtype=np.float64),
            voltage_l2=np.ones(3, dtype=np.float64),
            voltage_l3=np.ones(3, dtype=np.float64),
            current_l1=np.ones(2, dtype=np.float64),
            current_l2=np.ones(3, dtype=np.float64),
            current_l3=np.ones(3, dtype=np.float64),
            sample_rate=6000.0,
            first_sample_index=0,
            session_start_time=0.0,
        )