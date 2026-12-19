#include "dsp/rms.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace pqa::dsp {

RmsResult analyze_rms(common::ConstDoubleSpan samples) {
    if (samples.empty()) {
        throw std::invalid_argument("RMS input must not be empty");
    }

    long double square_sum = 0.0L;
    double peak = 0.0;
    double minimum = samples.front();
    for (const double value : samples) {
        if (!std::isfinite(value)) {
            throw std::invalid_argument("RMS input contains non-finite values");
        }
        square_sum += static_cast<long double>(value) * static_cast<long double>(value);
        peak = std::max(peak, std::abs(value));
        minimum = std::min(minimum, value);
    }
    const double rms = static_cast<double>(
        std::sqrt(square_sum / static_cast<long double>(samples.size())));
    const double crest = rms > 0.0 ? peak / rms : 0.0;
    return RmsResult{rms, peak, minimum, crest};
}

double true_rms(common::ConstDoubleSpan samples) {
    return analyze_rms(samples).rms;
}

}  // namespace pqa::dsp
