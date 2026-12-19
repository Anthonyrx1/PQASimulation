#pragma once

#include "common/types.hpp"

#include <vector>

namespace pqa::dsp {

double remove_mean(common::ConstDoubleSpan input, std::vector<double>& output);
void copy_samples(common::ConstDoubleSpan input, std::vector<double>& output);

}  // namespace pqa::dsp
