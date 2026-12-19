#pragma once

#include "common/outputs.hpp"

#include <array>
#include <cstddef>

namespace pqa::analysis {

struct HarmonicResult {
    std::array<double, 51> magnitudes{};
    double thd;
};

HarmonicResult analyze_harmonics(
    common::ConstDoubleSpan samples,
    double sample_rate_hz,
    double fundamental_frequency_hz,
    std::size_t h_max);

common::AnalysisBatch harmonics_batch(
    common::ConstDoubleSpan samples,
    common::ChannelId channel,
    common::QuantityId value_quantity,
    common::QuantityId thd_quantity,
    double sample_rate_hz,
    double fundamental_frequency_hz,
    std::size_t h_max,
    std::int64_t start_sample_index);

}  // namespace pqa::analysis
