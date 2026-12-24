from pathlib import Path
from typing import Mapping

if __import__("sys").version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomli as tomllib
    except ImportError as exc:
        raise RuntimeError("Python 3.11+ or the tomli package is required to read TOML") from exc

from pqa.domain.settings import (
    HarmonicSettings,
    NominalSettings,
    PQASettings,
    SamplingSettings,
    ScenarioSettings,
    ThresholdSettings,
    FeatureSettings,
    FlickerSettings,
)


def load_toml(path: str | Path) -> dict:
    toml_path = Path(path)
    if not toml_path.is_file():
        raise FileNotFoundError(f"TOML configuration not found: {toml_path}")
    try:
        with toml_path.open("rb") as stream:
            data = tomllib.load(stream)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Malformed TOML in {toml_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Configuration root must be a table: {toml_path}")
    return data


def _table(data: Mapping[str, object], name: str) -> Mapping[str, object]:
    table = data.get(name)
    if table is None:
        return data
    if not isinstance(table, Mapping):
        raise ValueError(f"{name} must be a TOML table")
    return table


def load_nominal_settings(path: str | Path) -> NominalSettings:
    data = load_toml(path)
    table = _table(data, "nominal")
    voltage = table.get("voltage_rms_l_n", table.get("voltage_rms", 120.0))
    current = table.get("current_rms", 10.0)
    frequency = table.get("fundamental_frequency_hz", table.get("frequency_hz", 60.0))
    return NominalSettings(
        voltage_rms_l_n=voltage,
        current_rms=current,
        fundamental_frequency_hz=frequency,
    )


def load_sampling_settings(path: str | Path) -> SamplingSettings:
    data = load_toml(path)
    table = _table(data, "sampling")
    sample_rate = table.get("sample_rate")
    block_size = table.get("block_size")
    if sample_rate is None or block_size is None:
        raise ValueError("sampling configuration requires sample_rate and block_size")
    return SamplingSettings(sample_rate=sample_rate, block_size=block_size)


def load_scenario_settings(path: str | Path) -> ScenarioSettings:
    data = load_toml(path)
    table = _table(data, "scenario")
    if "baseline" in data and isinstance(data["baseline"], Mapping):
        table = data["baseline"]

    frequency = table.get("fundamental_frequency_hz", table.get("frequency_hz", 60.0))
    voltage = table.get(
        "voltage_rms_l_n",
        table.get("fundamental_voltage_rms", table.get("voltage_rms", 120.0)),
    )
    voltage_offsets = table.get("voltage_phase_offsets_deg", (0.0, -120.0, 120.0))
    current = table.get("current_rms", 10.0)
    current_offsets = table.get("current_phase_offsets_deg", voltage_offsets)
    return ScenarioSettings(
        fundamental_frequency_hz=frequency,
        voltage_rms_l_n=voltage,
        voltage_phase_offsets_deg=tuple(voltage_offsets),
        current_rms=current,
        current_phase_offsets_deg=tuple(current_offsets),
    )


def load_disturbance_settings(path: str | Path) -> tuple[HarmonicSettings, ...]:
    data = load_toml(path)
    table = _table(data, "disturbances")
    if "harmonics" in table and isinstance(table["harmonics"], Mapping):
        harmonics_data: object = table["harmonics"]
    elif "harmonics" in data and isinstance(data["harmonics"], Mapping):
        harmonics_data = data["harmonics"]
    elif "harmonic" in table and isinstance(table["harmonic"], Mapping):
        harmonics_data = table["harmonic"]
    else:
        harmonics_data = table

    entries: list[Mapping[str, object]]
    if isinstance(harmonics_data, Mapping):
        harmonics_data = dict(harmonics_data)
        if "order" in harmonics_data:
            entries = [harmonics_data]
        else:
            entries = [
                value for value in harmonics_data.values()
                if isinstance(value, Mapping)
            ]
    else:
        entries = []

    settings = []
    for entry in entries:
        ratio = entry.get("amplitude_ratio", entry.get("H5_ratio", 0.0))
        channels = entry.get("affected_channels", ("L1", "L2", "L3"))
        if isinstance(channels, str):
            channels = tuple(part.strip() for part in channels.split(","))
        settings.append(
            HarmonicSettings(
                order=entry.get("order", 5),
                amplitude_ratio=ratio,
                phase_deg=entry.get("phase_deg", entry.get("phase", 0.0)),
                affected_channels=tuple(channels),
            )
        )
    return tuple(settings)


def load_threshold_settings(path: str | Path) -> ThresholdSettings:
    data = load_toml(path)
    table = _table(data, "thresholds")
    return ThresholdSettings(
        dip_fraction=table.get("dip_fraction", 0.90),
        swell_fraction=table.get("swell_fraction", 1.10),
        interruption_fraction=table.get("interruption_fraction", 0.10),
        hysteresis_fraction=table.get("hysteresis_fraction", 0.02),
        transient_fraction=table.get("transient_fraction", 0.20),
        inrush_multiplier=table.get("inrush_multiplier", 2.0),
    )


def load_feature_settings(path: str | Path) -> FeatureSettings:
    data = load_toml(path)
    table = _table(data, "features")
    enabled = table.get(
        "enabled_analyzers",
        (
            "VOLTS_AMPS_HERTZ",
            "HARMONICS",
            "UNBALANCE",
            "VOLTAGE_EVENTS",
            "FLICKER",
            "TRANSIENTS",
            "INRUSH",
            "MAINS_SIGNALING",
            "POWER_ENERGY",
        ),
    )
    if isinstance(enabled, str):
        enabled = tuple(part.strip() for part in enabled.split(","))
    flicker_table = table.get("flicker", data.get("flicker", {}))
    if not isinstance(flicker_table, Mapping):
        raise ValueError("flicker must be a TOML table")
    flicker = FlickerSettings(
        pst_interval_seconds=flicker_table.get("pst_interval_seconds", 600.0),
        plt_window_seconds=flicker_table.get("plt_window_seconds", 7200.0),
        nominal_voltage_v=flicker_table.get("nominal_voltage_v", 120.0),
        nominal_frequency_hz=flicker_table.get("nominal_frequency_hz", 60.0),
    )
    return FeatureSettings(
        enabled_analyzers=tuple(enabled),
        h_max=table.get("h_max", 50),
        tracking_minimum_fraction_of_u_din=table.get(
            "tracking_minimum_fraction_of_u_din",
            0.10,
        ),
        output_capacity=table.get("output_capacity", 1000),
        flicker=flicker,
        signaling_frequencies_hz=tuple(
            table.get("signaling_frequencies_hz", (1000.0,))
        ),
    )


def load_settings(config_dir: str | Path = "config") -> PQASettings:
    directory = Path(config_dir)
    nominal = load_nominal_settings(directory / "nominal.toml")
    sampling = load_sampling_settings(directory / "sampling.toml")
    scenario = load_scenario_settings(directory / "scenarios" / "baseline.toml")
    disturbances = load_disturbance_settings(directory / "scenarios" / "disturbances.toml")
    thresholds_path = directory / "thresholds.toml"
    features_path = directory / "features.toml"
    thresholds = (
        load_threshold_settings(thresholds_path)
        if thresholds_path.is_file()
        else ThresholdSettings()
    )
    features = (
        load_feature_settings(features_path)
        if features_path.is_file()
        else FeatureSettings()
    )
    return PQASettings(
        nominal=nominal,
        sampling=sampling,
        scenario=scenario,
        disturbances=disturbances,
        thresholds=thresholds,
        features=features,
    )


load_config = load_settings