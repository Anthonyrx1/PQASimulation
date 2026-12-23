from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from pqa.config.loader import load_settings, load_toml
from pqa.domain.settings import (
    FlickerSettings,
    HarmonicSettings,
    NominalSettings,
    PQASettings,
    SamplingSettings,
    ScenarioSettings,
)


CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


def test_load_nominal_configuration():
    settings = load_settings(CONFIG_DIR)
    assert settings.nominal.voltage_rms_l_n == 120.0
    assert settings.sampling.sample_rate == 60_000.0
    assert settings.sampling.block_size == 512
    assert settings.scenario.fundamental_frequency_hz == 60.0
    assert settings.scenario.voltage_phase_offsets_deg == (0.0, -120.0, 120.0)


def test_dataclasses_are_frozen_and_validate():
    nominal = NominalSettings()
    with pytest.raises(FrozenInstanceError):
        nominal.voltage_rms_l_n = 1.0

    with pytest.raises(ValueError):
        SamplingSettings(sample_rate=0.0, block_size=512)
    with pytest.raises(ValueError):
        SamplingSettings(sample_rate=60_000.0, block_size=0)
    with pytest.raises(ValueError):
        ScenarioSettings(fundamental_frequency_hz=-60.0)
    with pytest.raises(ValueError):
        HarmonicSettings(order=1)
    with pytest.raises(ValueError):
        HarmonicSettings(amplitude_ratio=-0.1)
    with pytest.raises(ValueError):
        HarmonicSettings(affected_channels=("N",))


@pytest.mark.parametrize(
    ("name", "settings"),
    [
        ("nominal", NominalSettings(voltage_rms_l_n=120.0, current_rms=10.0)),
        ("sampling", SamplingSettings(sample_rate=60_000.0, block_size=512)),
        ("scenario", ScenarioSettings()),
        ("harmonic", HarmonicSettings(order=5, amplitude_ratio=0.1)),
    ],
)
def test_settings_instances(name, settings):
    assert settings is not None


def test_malformed_toml_is_rejected(tmp_path):
    path = tmp_path / "bad.toml"
    path.write_text("[sampling\nsample_rate = 6000", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed TOML"):
        load_toml(path)


def test_missing_required_sampling_value_is_rejected(tmp_path):
    path = tmp_path / "sampling.toml"
    path.write_text("[sampling]\nsample_rate = 6000\n", encoding="utf-8")
    from pqa.config.loader import load_sampling_settings

    with pytest.raises(ValueError, match="requires sample_rate and block_size"):
        load_sampling_settings(path)


def test_flicker_settings_are_loaded_and_validated():
    settings = load_settings(CONFIG_DIR)
    assert "FLICKER" in settings.features.enabled_analyzers
    assert settings.features.flicker.pst_interval_seconds == 600.0
    assert settings.features.flicker.plt_window_seconds == 7200.0
    with pytest.raises(ValueError, match="pst_interval_seconds"):
        FlickerSettings(pst_interval_seconds=0.0)