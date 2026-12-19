#include "dsp/aggregation.hpp"

#include <stdexcept>

namespace pqa::dsp {

void CompensatedSum::add(double value) noexcept {
    if (!value) {
        return;
    }
    const long double adjusted =
        static_cast<long double>(value) - compensation_;
    const long double next = sum_ + adjusted;
    compensation_ = (next - sum_) - adjusted;
    sum_ = next;
}

double CompensatedSum::value() const noexcept {
    return static_cast<double>(sum_);
}

void CompensatedSum::reset() noexcept {
    sum_ = 0.0L;
    compensation_ = 0.0L;
}

double mean(common::ConstDoubleSpan input) {
    if (input.empty()) {
        throw std::invalid_argument("mean input must not be empty");
    }
    CompensatedSum sum;
    for (double value : input) {
        sum.add(value);
    }
    return sum.value() / static_cast<double>(input.size());
}

}  // namespace pqa::dsp
