import numpy as np


# Duration bands for IEEE 1159-2019 informational categorization.
# These are separate from the project-specific detector thresholds.
def duration_category(duration_seconds, fundamental_frequency_hz=60.0):
    cycles = duration_seconds * fundamental_frequency_hz
    if 0.5 <= cycles < 30:
        return "Instantaneous"
    if 30 <= cycles and duration_seconds < 3.0:
        return "Momentary"
    if 3.0 <= duration_seconds < 60.0:
        return "Temporary"
    if duration_seconds >= 60.0:
        return "Sustained"
    return "Undeclared"


def magnitude_category(disturbance_kind, extreme_rms, reference_rms):
    per_unit = extreme_rms / reference_rms
    if disturbance_kind == "SAG":
        if 0.1 <= per_unit < 0.9:
            return "Sag"
        return "Outside selected IEEE 1159 magnitude category"
    if disturbance_kind == "SWELL":
        if 1.1 <= per_unit <= 1.8:
            return "Swell"
        return "Outside selected IEEE 1159 magnitude category"
    if disturbance_kind == "INTERRUPTION":
        if per_unit < 0.1:
            return "Interruption"
        return "Outside selected IEEE 1159 magnitude category"
    raise ValueError("unknown disturbance kind")


def event_duration_seconds(event, sample_rate):
    if event.end_sample_index is None:
        return None
    return (event.end_sample_index - event.start_sample_index) / sample_rate


def test_instantaneous_and_momentary_duration_categories():
    assert duration_category(20.0 / 60.0) == "Instantaneous"
    assert duration_category(100.0 / 60.0) == "Momentary"
    assert duration_category(1.0) == "Momentary"
    assert duration_category(10.0) == "Temporary"
    assert duration_category(120.0) == "Sustained"
    assert duration_category(0.001) == "Undeclared"


def test_sag_swell_and_interruption_magnitude_categories():
    assert magnitude_category("SAG", 107.0, 120.0) == "Sag"
    assert magnitude_category("SWELL", 132.1, 120.0) == "Swell"
    assert magnitude_category("INTERRUPTION", 11.0, 120.0) == "Interruption"
    assert magnitude_category("SAG", 120.0, 120.0).startswith("Outside")
    assert magnitude_category("SWELL", 120.0, 120.0).startswith("Outside")


def test_event_duration_uses_exposed_start_end_and_sample_rate():
    class Event:
        start_sample_index = 100
        end_sample_index = 1000

    event = Event()
    duration = event_duration_seconds(event, 6000.0)
    assert np.isclose(duration, 900.0 / 6000.0)
    assert duration_category(duration) == "Instantaneous"

    class OpenEvent:
        start_sample_index = 100
        end_sample_index = None

    assert event_duration_seconds(OpenEvent(), 6000.0) is None
