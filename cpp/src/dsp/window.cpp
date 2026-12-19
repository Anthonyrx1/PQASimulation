#include "dsp/window.hpp"

#include <stdexcept>

namespace pqa::dsp {

void apply_window(
    common::ConstDoubleSpan input,
    WindowType type,
    std::vector<double>& output) {
    if (type != WindowType::Rectangular) {
        throw std::invalid_argument("unsupported window type");
    }
    output.assign(input.begin(), input.end());
}

}  // namespace pqa::dsp
