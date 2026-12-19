#pragma once

#include "common/outputs.hpp"

namespace pqa::analysis {

struct PowerMeasurement {
    double active_watts;
    double reactive_var;
    double apparent_va;
    double power_factor;
    double distortion_va;
};

PowerMeasurement analyze_power(
    common::ConstDoubleSpan voltage,
    common::ConstDoubleSpan current,
    double sample_rate_hz,
    double nominal_frequency_hz);

common::AnalysisBatch power_energy_batch(
    common::ConstDoubleSpan voltage_l1,
    common::ConstDoubleSpan voltage_l2,
    common::ConstDoubleSpan voltage_l3,
    common::ConstDoubleSpan current_l1,
    common::ConstDoubleSpan current_l2,
    common::ConstDoubleSpan current_l3,
    double sample_rate_hz,
    double nominal_frequency_hz,
    std::int64_t start_sample_index);

}  // namespace pqa::analysis
