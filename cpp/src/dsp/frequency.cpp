#include "dsp/frequency.hpp"

#include <cmath>
#include <stdexcept>

namespace pqa::dsp {

FrequencyEstimate estimate_frequency(
    common::ConstDoubleSpan samples,
    double sample_rate_hz,
    double nominal_frequency_hz,
    double minimum_amplitude) {
    if (samples.size() < 4) {
        throw std::invalid_argument("frequency estimation requires at least four samples");
    }
    if (!std::isfinite(sample_rate_hz) || sample_rate_hz <= 0.0 ||
        !std::isfinite(nominal_frequency_hz) || nominal_frequency_hz <= 0.0 ||
        !std::isfinite(minimum_amplitude) || minimum_amplitude < 0.0) {
        throw std::invalid_argument("invalid frequency estimation parameters");
    }

    std::size_t crossings = 0;
    std::int64_t first_crossing = -1;
    std::int64_t last_crossing = -1;
    double sum = 0.0;
    for (double value : samples) {
        sum += value;
    }
    const double mean = sum / static_cast<double>(samples.size());

    bool previous_below = samples.front() < mean;
    for (std::size_t index = 1; index < samples.size(); ++index) {
        const bool below = samples[index] < mean;
        if (below != previous_below) {
            if (index > 0) {
                const double y0 = samples[index - 1] - mean;
                const double y1 = samples[index] - mean;
                const double fraction = y1 == y0 ? 0.0 : -y0 / (y1 - y0);
                const double crossing = static_cast<double>(index - 1) + fraction;
                if (first_crossing < 0) {
                    first_crossing = static_cast<std::int64_t>(crossing);
                }
                last_crossing = static_cast<std::int64_t>(crossing);
                ++crossings;
            }
        }
        previous_below = below;
    }

    long double square_sum = 0.0L;
    for (double value : samples) {
        square_sum += static_cast<long double>(value - mean) *
                      static_cast<long double>(value - mean);
    }
    const double rms = static_cast<double>(
        std::sqrt(square_sum / static_cast<long double>(samples.size())));
    if (rms < minimum_amplitude || crossings < 3 ||
        last_crossing <= first_crossing) {
        return FrequencyEstimate{nominal_frequency_hz, false};
    }

    const double elapsed_samples =
        static_cast<double>(last_crossing - first_crossing);
    const double periods = static_cast<double>(crossings - 1) / 2.0;
    if (periods <= 0.0) {
        return FrequencyEstimate{nominal_frequency_hz, false};
    }
    const double estimated = sample_rate_hz * periods / elapsed_samples;
    const double allowed_ratio = 0.05;
    const bool locked =
        estimated >= nominal_frequency_hz * (1.0 - allowed_ratio) &&
        estimated <= nominal_frequency_hz * (1.0 + allowed_ratio);
    return FrequencyEstimate{
        locked ? estimated : nominal_frequency_hz,
        locked
    };
}

}  // namespace pqa::dsp
