#include "dsp/conditioning.hpp"

#include <algorithm>
#include <stdexcept>

namespace pqa::dsp {

double remove_mean(common::ConstDoubleSpan input, std::vector<double>& output) {
    if (input.empty()) {
        throw std::invalid_argument("conditioning input must not be empty");
    }
    long double sum = 0.0L;
    for (const double value : input) {
        sum += static_cast<long double>(value);
    }
    const double mean = static_cast<double>(sum / static_cast<long double>(input.size()));
    output.assign(input.begin(), input.end());
    for (double& value : output) {
        value -= mean;
    }
    return mean;
}

void copy_samples(common::ConstDoubleSpan input, std::vector<double>& output) {
    output.assign(input.begin(), input.end());
}

}  // namespace pqa::dsp
