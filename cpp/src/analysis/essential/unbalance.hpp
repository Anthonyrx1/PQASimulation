#pragma once

#include "common/outputs.hpp"

namespace pqa::analysis {

struct SymmetricalComponents {
    double positive_ratio;
    double negative_ratio;
    double zero_ratio;
};

SymmetricalComponents analyze_voltage_unbalance(
    common::ConstDoubleSpan l1,
    common::ConstDoubleSpan l2,
    common::ConstDoubleSpan l3,
    double sample_rate_hz,
    double fundamental_frequency_hz);

}  // namespace pqa::analysis
