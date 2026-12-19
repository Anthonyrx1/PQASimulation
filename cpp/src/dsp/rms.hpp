#pragma once

#include "common/types.hpp"

namespace pqa::dsp {

struct RmsResult {
    double rms;
    double peak;
    double minimum;
    double crest_factor;
};

RmsResult analyze_rms(common::ConstDoubleSpan samples);
double true_rms(common::ConstDoubleSpan samples);

}  // namespace pqa::dsp
