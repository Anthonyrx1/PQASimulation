from pathlib import Path
import tomllib

import numpy as np

from pqa.domain.results import (
    AnalyzerId,
    ChannelId,
    QualityFlags,
    QuantityId,
)
from pqa.domain.signal import SampleBlock
from pqa.engine_bridge.native_engine import NativeEngine


REFERENCE = Path(__file__).with_name("reference_cases.toml")


def reference_cases():
    with REFERENCE.open("rb") as stream:
        return tomllib.load(stream)


def engine(sample_rate=6000.0, h_max=50):
    return NativeEngine({
        "nominal_frequency_hz": 60.0,
        "u_din": 120.0,
        "nominal_current": 10.0,
        "sample_rate": sample_rate,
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


def waveform_block(start_index, size, sample_rate=6000.0):
    n = np.arange(start_index, start_index + size, dtype=np.float64)
    t = n / sample_rate
    omega = 2 * np.pi * 60.0
    l1 = np.sqrt(2) * 120 * np.sin(omega * t)
    l2 = np.sqrt(2) * 120 * np.sin(omega * t - 2 * np.pi / 3)
    l3 = np.sqrt(2) * 120 * np.sin(omega * t + 2 * np.pi / 3)
    i1 = np.sqrt(2) * 10 * np.sin(omega * t)
    i2 = np.sqrt(2) * 10 * np.sin(omega * t - 2 * np.pi / 3)
    i3 = np.sqrt(2) * 10 * np.sin(omega * t + 2 * np.pi / 3)
    return SampleBlock(
        voltage_l1=l1,
        voltage_l2=l2,
        voltage_l3=l3,
        current_l1=i1,
        current_l2=i2,
        current_l3=i3,
        sample_rate=sample_rate,
        first_sample_index=start_index,
        session_start_time=1234.0,
    )


def find_record(batch, analyzer, quantity, channel=None):
    for record in batch.records:
        if record.analyzer is analyzer and record.quantity is quantity:
            if channel is None or record.channel is channel:
                return record
    raise AssertionError(
        f"Missing record analyzer={analyzer} quantity={quantity} channel={channel}"
    )


def test_reference_cases_file_contains_independent_structured_cases():
    cases = reference_cases()
    assert set(cases) >= {
        "pure_sine",
        "dc_offset_sine",
        "multi_harmonic",
        "single_phase_sag",
        "balanced_fortescue",
        "power_in_phase",
    }
    for case in cases.values():
        assert case["sample_rate"] > 0
        assert case["nominal_frequency_hz"] == 60.0
        assert case["u_din"] > 0


def test_native_measurements_multi_block_metadata_and_reference_tolerances():
    cases = reference_cases()
    pure = cases["pure_sine"]
    native = engine(pure["sample_rate"])

    for start in (0, 1000):
        batch = native.process(waveform_block(start, 1000, pure["sample_rate"]))
        assert batch.dropped_records == 0

        voltage_l1 = find_record(
            batch,
            AnalyzerId.RMS,
            QuantityId.VOLTAGE_RMS,
            ChannelId.L1,
        )
        assert np.isclose(
            voltage_l1.value,
            pure["expected_rms"][0],
            rtol=pure["rms_tolerance_relative"],
            atol=pure["rms_tolerance_absolute"],
        )
        assert voltage_l1.global_start_sample_index == start
        assert voltage_l1.sample_count == 1000
        assert voltage_l1.flags is QualityFlags.NONE

        active = find_record(
            batch,
            AnalyzerId.POWER_ENERGY,
            QuantityId.ACTIVE_POWER,
            ChannelId.L1,
        )
        apparent = find_record(
            batch,
            AnalyzerId.POWER_ENERGY,
            QuantityId.APPARENT_POWER,
            ChannelId.L1,
        )
        distortion = find_record(
            batch,
            AnalyzerId.POWER_ENERGY,
            QuantityId.DISTORTION_POWER,
            ChannelId.L1,
        )
        power_case = cases["power_in_phase"]
        assert np.isclose(
            active.value,
            power_case["expected_active_power"],
            rtol=power_case["power_tolerance_relative"],
            atol=power_case["power_tolerance_absolute"],
        )
        assert np.isclose(
            apparent.value,
            power_case["expected_apparent_power"],
            rtol=power_case["power_tolerance_relative"],
            atol=power_case["power_tolerance_absolute"],
        )
        assert np.isclose(
            distortion.value,
            power_case["expected_distortion_power"],
            rtol=power_case["power_tolerance_relative"],
            atol=power_case["power_tolerance_absolute"],
        )
        for record in (active, apparent, distortion):
            assert record.global_start_sample_index == start
            assert record.sample_count == 1000
            assert record.channel is ChannelId.L1
            assert record.flags is QualityFlags.NONE
