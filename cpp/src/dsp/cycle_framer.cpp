#include "dsp/cycle_framer.hpp"

#include "dsp/resampler.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace pqa::dsp {

CycleFramer::CycleFramer(
    double sample_rate_hz,
    double nominal_frequency_hz,
    std::size_t cycle_count)
    : sample_rate_hz_(sample_rate_hz),
      nominal_frequency_hz_(nominal_frequency_hz),
      tracked_frequency_hz_(nominal_frequency_hz),
      cycle_count_(cycle_count) {
    if (!std::isfinite(sample_rate_hz_) || sample_rate_hz_ <= 0.0 ||
        !std::isfinite(nominal_frequency_hz_) || nominal_frequency_hz_ <= 0.0 ||
        cycle_count_ == 0) {
        throw std::invalid_argument("invalid cycle framer parameters");
    }
    buffer_.reserve(cycle_count_ * 4096);
}

void CycleFramer::reset() noexcept {
    buffer_.clear();
    tracked_frequency_hz_ = nominal_frequency_hz_;
}

void CycleFramer::push(common::ConstDoubleSpan samples) {
    buffer_.insert(buffer_.end(), samples.begin(), samples.end());
}

std::optional<std::vector<double>> CycleFramer::synchronized_window() {
    const std::size_t nominal_window =
        static_cast<std::size_t>(std::llround(
            static_cast<double>(cycle_count_) * sample_rate_hz_ /
            nominal_frequency_hz_));
    if (buffer_.size() < nominal_window) {
        return std::nullopt;
    }

    std::vector<double> window(buffer_.begin(), buffer_.begin() + nominal_window);
    buffer_.erase(buffer_.begin(), buffer_.begin() + nominal_window);
    return window;
}

double CycleFramer::tracked_frequency_hz() const noexcept {
    return tracked_frequency_hz_;
}

}  // namespace pqa::dsp
