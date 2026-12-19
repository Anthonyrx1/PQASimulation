#pragma once

#include "common/types.hpp"

#include <vector>

namespace pqa::dsp {

enum class WindowType : std::uint8_t {
    Rectangular
};

void apply_window(
    common::ConstDoubleSpan input,
    WindowType type,
    std::vector<double>& output);

}  // namespace pqa::dsp
