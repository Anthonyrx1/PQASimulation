#pragma once

#include "common/outputs.hpp"

namespace pqa::analysis {

struct ElectricalMeasurement {
    double voltage_l1_rms;
    double voltage_l2_rms;
    double voltage_l3_rms;
    double current_l1_rms;
    double current_l2_rms;
    double current_l3_rms;
    double frequency_hz;
    bool frequency_locked;
};

ElectricalMeasurement analyze_v_i_hz(
    common::ConstDoubleSpan voltage_l1,
    common::ConstDoubleSpan voltage_l2,
    common::ConstDoubleSpan voltage_l3,
    common::ConstDoubleSpan current_l1,
    common::ConstDoubleSpan current_l2,
    common::ConstDoubleSpan current_l3,
    double sample_rate_hz,
    double nominal_frequency_hz,
    double tracking_minimum_amplitude,
    std::int64_t start_sample_index);

common::AnalysisBatch volts_amps_hertz_batch(
    common::ConstDoubleSpan voltage_l1,
    common::ConstDoubleSpan voltage_l2,
    common::ConstDoubleSpan voltage_l3,
    common::ConstDoubleSpan current_l1,
    common::ConstDoubleSpan current_l2,
    common::ConstDoubleSpan current_l3,
    double sample_rate_hz,
    double nominal_frequency_hz,
    double tracking_minimum_amplitude,
    std::int64_t start_sample_index);

}  // namespace pqa::analysis
