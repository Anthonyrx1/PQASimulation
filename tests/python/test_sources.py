import numpy as np
import pytest

from pqa.domain.settings import (
    FeatureSettings,
    HarmonicSettings,
    PQASettings,
    SamplingSettings,
    ScenarioSettings,
)
from pqa.domain.signal import SampleBlock
from pqa.sources.disturbances.amplitude import (
    AmplitudeDisturbance,
    TimedAmplitudeEvent,
)
from pqa.sources.disturbances.harmonics import HarmonicDisturbance
from pqa.sources.disturbances.unbalance import (
    TimedUnbalanceEvent,
    UnbalanceDisturbance,
)
from pqa.sources.file_source import FileSource
from pqa.sources.generator import WaveformGenerator
from pqa.sources.random_scenario import RandomScenarioSource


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


def file_settings(sample_rate=1000.0, block_size=16, h_max=5):
    return PQASettings(
        sampling=SamplingSettings(sample_rate=sample_rate, block_size=block_size),
        scenario=ScenarioSettings(fundamental_frequency_hz=50.0),
        features=FeatureSettings(h_max=h_max),
    )


def csv_waveform(rows=43, sample_rate=1000.0, *, nonuniform_at=None):
    headers = ["t", "V_L1", "V_L2", "V_L3", "I_L1", "I_L2", "I_L3", "I_N"]
    lines = [",".join(headers)]
    for index in range(rows):
        timestamp = index / sample_rate
        if index == nonuniform_at:
            timestamp += 0.0002
        values = [timestamp, 120, -60, -60, 10, -5, -5, 0.25]
        lines.append(",".join(str(value) for value in values))
    return "\n".join(lines)


def test_file_source_csv_mapping_chunking_partial_and_reset(tmp_path):
    path = tmp_path / "input.csv"
    path.write_text(csv_waveform(), encoding="utf-8")
    source = FileSource(path, file_settings())

    blocks = []
    while True:
        block = source.next_block()
        if block is None:
            break
        blocks.append(block)
    assert [block.block_size for block in blocks] == [16, 16, 11]
    assert [block.first_sample_index for block in blocks] == [0, 16, 32]
    assert blocks[0].neutral_current[0] == pytest.approx(0.25)
    assert not blocks[-1].voltage_l1.flags.writeable
    assert source.next_block() is None

    source.reset()
    assert source.next_block().first_sample_index == 0


def test_file_source_rejects_nonuniform_time_and_nyquist(tmp_path):
    nonuniform = tmp_path / "nonuniform.csv"
    nonuniform.write_text(
        csv_waveform(nonuniform_at=10),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Nonuniform timestamps"):
        FileSource(nonuniform, file_settings())

    nyquist = tmp_path / "nyquist.csv"
    nyquist.write_text(
        csv_waveform(rows=1000, sample_rate=6000.0),
        encoding="utf-8",
    )
    settings = PQASettings(
        sampling=SamplingSettings(sample_rate=6000.0, block_size=512),
        scenario=ScenarioSettings(fundamental_frequency_hz=60.0),
        features=FeatureSettings(h_max=50),
    )
    with pytest.raises(ValueError, match="Nyquist requirement"):
        FileSource(nyquist, settings)


def test_file_source_json_requires_explicit_units_and_valid_channels(tmp_path):
    path = tmp_path / "input.json"
    channels = {
        "V_L1": [120.0] * 20,
        "V_L2": [-60.0] * 20,
        "V_L3": [-60.0] * 20,
        "I_L1": [10.0] * 20,
        "I_L2": [-5.0] * 20,
        "I_L3": [-5.0] * 20,
    }
    payload = {
        "sample_rate": 1000,
        "units": {"time": "s", "voltage": "V", "current": "A"},
        "channels": channels,
        "time": [index / 1000.0 for index in range(20)],
        "session_start_time": 1700000000.0,
    }
    import json

    path.write_text(json.dumps(payload), encoding="utf-8")
    source = FileSource(path, file_settings())
    block = source.next_block()
    assert block.block_size == 16
    assert block.session_start_time == 1700000000.0
    assert source.next_block().block_size == 4
    assert source.next_block() is None

    payload["units"]["voltage"] = "kV"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="JSON units"):
        FileSource(path, file_settings())


def test_file_source_comtrade_missing_dependency_is_informative(tmp_path, monkeypatch):
    import sys

    cfg = tmp_path / "record.cfg"
    dat = tmp_path / "record.dat"
    cfg.write_text("", encoding="utf-8")
    dat.write_bytes(b"")
    monkeypatch.setitem(sys.modules, "comtrade", None)
    with pytest.raises(ImportError, match="pip install comtrade"):
        FileSource(cfg, file_settings())


def test_timed_amplitude_disturbance_is_additive_and_cycle_bounded():
    event = TimedAmplitudeEvent(
        start_seconds=1.0,
        duration_seconds=1.0,
        rms_fraction=0.5,
    )
    disturbance = AmplitudeDisturbance((event,))
    n = np.arange(2500, dtype=np.float64)
    delta = disturbance.apply(n, 1000.0, 50.0, 120.0, (0.0, -120.0, 120.0))
    baseline = 120.0 * np.sqrt(2.0) * np.sin(2.0 * np.pi * 50.0 * n / 1000.0)
    np.testing.assert_array_equal(delta[0][:1000], np.zeros(1000))
    np.testing.assert_allclose(
        delta[0][1000:2000],
        -0.5 * baseline[1000:2000],
        atol=1e-10,
    )
    np.testing.assert_array_equal(delta[0][2000:], np.zeros(500))

    too_short = AmplitudeDisturbance((
        TimedAmplitudeEvent(0.0, 0.01, 0.5),
    ))
    with pytest.raises(ValueError, match="at least one fundamental cycle"):
        too_short.apply(np.arange(100.0), 1000.0, 50.0, 120.0, (0.0, -120.0, 120.0))


def test_timed_unbalance_only_changes_configured_phase():
    disturbance = UnbalanceDisturbance((
        TimedUnbalanceEvent(
            start_seconds=1.0,
            duration_seconds=1.0,
            magnitude_factors=(1.0, 0.8, 1.0),
        ),
    ))
    n = np.arange(2500, dtype=np.float64)
    l1, l2, l3 = disturbance.apply(
        n, 1000.0, 50.0, 120.0, (0.0, -120.0, 120.0)
    )
    np.testing.assert_array_equal(l1, np.zeros_like(n))
    np.testing.assert_array_equal(l3, np.zeros_like(n))
    baseline_l2 = 120.0 * np.sqrt(2.0) * np.sin(
        2.0 * np.pi * 50.0 * n / 1000.0 - 2.0 * np.pi / 3.0
    )
    np.testing.assert_allclose(l2[1000:2000], -0.2 * baseline_l2[1000:2000])


def test_random_scenario_is_seeded_finite_and_trims_final_block():
    settings = PQASettings(
        sampling=SamplingSettings(sample_rate=1000.0, block_size=256),
        scenario=ScenarioSettings(fundamental_frequency_hz=50.0),
        features=FeatureSettings(h_max=5),
    )
    first = RandomScenarioSource(settings, duration_seconds=1.3, seed=9341)
    second = RandomScenarioSource(settings, duration_seconds=1.3, seed=9341)
    first_blocks = []
    second_blocks = []
    while (block := first.next_block()) is not None:
        first_blocks.append(block)
    while (block := second.next_block()) is not None:
        second_blocks.append(block)

    assert first.seed == 9341
    assert first.session_metadata["random_seed"] == 9341
    assert first.effective_harmonic_max == 5
    assert sum(block.block_size for block in first_blocks) == 1300
    assert first_blocks[-1].block_size == 20
    assert [block.first_sample_index for block in first_blocks] == [
        block.first_sample_index for block in second_blocks
    ]
    for left, right in zip(first_blocks, second_blocks):
        np.testing.assert_array_equal(left.voltage_l1, right.voltage_l1)
        np.testing.assert_array_equal(left.voltage_l2, right.voltage_l2)
        np.testing.assert_array_equal(left.voltage_l3, right.voltage_l3)

    first.reset()
    repeated = []
    while (block := first.next_block()) is not None:
        repeated.append(block)
    for left, right in zip(first_blocks, repeated):
        np.testing.assert_array_equal(left.voltage_l1, right.voltage_l1)
        np.testing.assert_array_equal(left.voltage_l2, right.voltage_l2)
        np.testing.assert_array_equal(left.voltage_l3, right.voltage_l3)