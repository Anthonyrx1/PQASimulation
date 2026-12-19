#pragma once

#include "common/types.hpp"

#include <optional>

namespace pqa::dsp {

struct FrequencyEstimate {
    double frequency_hz;
    bool locked;
};

FrequencyEstimate estimate_frequency(
    common::ConstDoubleSpan samples,
    double sample_rate_hz,
    double nominal_frequency_hz,
    double minimum_amplitude);

}  // namespace pqa::dsp
