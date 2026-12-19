#pragma once

#include "common/types.hpp"

#include <vector>

namespace pqa::dsp {

void resample_linear(
    common::ConstDoubleSpan input,
    std::size_t output_size,
    std::vector<double>& output);

}  // namespace pqa::dsp
