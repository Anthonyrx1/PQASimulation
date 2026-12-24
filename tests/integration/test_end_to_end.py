import csv
import os
import subprocess
import sys

import numpy as np

from pqa.app import bootstrap
from pqa.engine_bridge.native_engine import NativeEngine
from pqa.recording.session_log import SessionLog
from pqa.sources.file_source import FileSource
from pqa.sources.random_scenario import RandomScenarioSource
from pqa.sources.generator import WaveformGenerator
from pqa.domain.settings import PQASettings, SamplingSettings, ScenarioSettings


def test_generator_native_engine_end_to_end():
    settings = PQASettings(
        sampling=SamplingSettings(sample_rate=60000.0, block_size=512),
        scenario=ScenarioSettings(),
    )
    generator = WaveformGenerator(settings)
    engine = NativeEngine({
        "nominal_frequency_hz": 60.0,
        "u_din": 120.0,
        "nominal_current": 10.0,
        "sample_rate": 60000.0,
        "block_size": 512,
        "h_max": 50,
        "output_capacity": 1000,
        "tracking_minimum_amplitude": 12.0,
    })

    block = generator.next_block()
    batch = engine.process(block)
    assert block.block_size == 512
    assert batch.records
    assert all(np.isfinite(record.value) for record in batch.records)


def test_bootstrap_factories_wire_fresh_engine_sources_and_session_logs(
    tmp_path,
    monkeypatch,
):
    settings = bootstrap.load_application_settings()
    created_engines = []

    class EngineStub:
        def __init__(self, config):
            self.config = config
            created_engines.append(self)

        def reset(self):
            pass

        def process(self, block):
            raise AssertionError(
                f"session should not be started in this factory test: {block!r}"
            )

        def flush(self):
            raise AssertionError("session should not be started in this factory test")

    monkeypatch.setattr(bootstrap, "NativeEngine", EngineStub)

    csv_path = tmp_path / "input.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("t", "V_L1", "V_L2", "V_L3", "I_L1", "I_L2", "I_L3"))
        for index in range(1000):
            writer.writerow(
                (
                    index / settings.sampling.sample_rate,
                    120.0,
                    -60.0,
                    -60.0,
                    10.0,
                    -5.0,
                    -5.0,
                )
            )

    file_session = bootstrap.create_session(
        settings,
        "file",
        {"path": str(csv_path)},
        log_directory=tmp_path / "logs",
    )
    random_session = bootstrap.create_session(
        settings,
        "random",
        {"duration_seconds": "2.0", "seed": "24680"},
        log_directory=tmp_path / "logs",
    )
    try:
        assert isinstance(file_session.source, FileSource)
        assert isinstance(random_session.source, RandomScenarioSource)
        assert file_session.engine is created_engines[0]
        assert random_session.engine is created_engines[1]
        assert file_session.engine is not random_session.engine
        assert all(isinstance(session.sink, SessionLog) for session in (file_session, random_session))
        assert file_session.sink.path.parent == tmp_path / "logs"
        assert file_session.sink.metadata["sample_rate"] == settings.sampling.sample_rate
        assert random_session.sink.metadata["sample_rate"] == settings.sampling.sample_rate
        assert random_session.source.seed == 24680
        config = created_engines[0].config
        assert set(config) == {
            "nominal_frequency_hz",
            "u_din",
            "nominal_current",
            "sample_rate",
            "block_size",
            "h_max",
            "output_capacity",
            "tracking_minimum_amplitude",
            "thresholds",
            "enabled_analyzers",
            "flicker",
            "signaling_frequencies_hz",
        }
        assert config["thresholds"]["dip_fraction"] == settings.thresholds.dip_fraction
    finally:
        file_session.sink.close()
        random_session.sink.close()


def test_ui_modules_do_not_import_recording_implementations():
    environment = os.environ.copy()
    source_root = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "src")
    )
    environment["PYTHONPATH"] = source_root + os.pathsep + environment.get("PYTHONPATH", "")
    command = (
        "import sys; "
        "import pqa.ui.application; "
        "import pqa.ui.dashboard; "
        "import pqa.ui.views.logger; "
        "assert 'pqa.recording' not in sys.modules"
    )
    completed = subprocess.run(
        [sys.executable, "-c", command],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )
    assert completed.returncode == 0, completed.stderr