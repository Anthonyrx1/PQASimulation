import numpy as np

from pqa.engine_bridge.native_engine import NativeEngine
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