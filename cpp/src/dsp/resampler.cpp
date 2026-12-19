#include "dsp/resampler.hpp"

#include <stdexcept>

namespace pqa::dsp {

void resample_linear(
    common::ConstDoubleSpan input,
    std::size_t output_size,
    std::vector<double>& output) {
    if (input.empty()) {
        throw std::invalid_argument("resampler input must not be empty");
    }
    if (output_size == 0) {
        throw std::invalid_argument("resampler output size must be positive");
    }
    if (output_size == 1) {
        output.assign(1, input[0]);
        return;
    }

    output.resize(output_size);
    const double maximum =
        static_cast<double>(input.size() - 1);
    for (std::size_t index = 0; index < output_size; ++index) {
        const double position =
            maximum * static_cast<double>(index) /
            static_cast<double>(output_size - 1);
        const auto lower = static_cast<std::size_t>(position);
        const std::size_t upper =
            lower + 1 < input.size() ? lower + 1 : lower;
        const double fraction = position - static_cast<double>(lower);
        output[index] =
            input[lower] * (1.0 - fraction) + input[upper] * fraction;
    }
}

}  // namespace pqa::dsp
