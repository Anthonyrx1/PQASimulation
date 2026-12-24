#include "analysis/specialized/mains_signaling.hpp"
#include "dsp/fft.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace pqa::analysis {

MainsSignalingAnalyzer::MainsSignalingAnalyzer(const common::EngineConfig& config)
    : config_(config),
      window_size_(static_cast<std::size_t>(std::llround(
          0.200 * config.sample_rate_hz))) {
    if (window_size_ == 0) {
        throw std::invalid_argument("invalid mains signaling window");
    }
    for (double frequency : config.mains_signaling.signaling_frequencies_hz) {
        if (!std::isfinite(frequency) || frequency <= 0.0 ||
            frequency >= config.sample_rate_hz / 2.0) {
            throw std::invalid_argument(
                "signaling frequency must be positive and below Nyquist");
        }
        const double bin_width = config.sample_rate_hz /
                                 static_cast<double>(window_size_);
        const double bins = frequency / bin_width;
        if (std::llround(bins) != bins) {
            throw std::invalid_argument(
                "signaling frequency must align to an exact 200 ms FFT bin");
        }
        if (std::fmod(frequency, 5.0) != 0.0) {
            throw std::invalid_argument(
                "signaling frequency must be a multiple of 5 Hz");
        }
    }
    reset();
}

void MainsSignalingAnalyzer::reset() noexcept {
    window_start_ = 0;
    for (std::size_t phase = 0; phase < 3; ++phase) {
        windows_[phase].assign(window_size_, 0.0);
        window_counts_[phase] = 0;
    }
    window_start_ += static_cast<std::int64_t>(window_size_);
}

void MainsSignalingAnalyzer::process(
    common::ConstDoubleSpan l1,
    common::ConstDoubleSpan l2,
    common::ConstDoubleSpan l3,
    std::int64_t first_sample_index) {
    const std::array<common::ConstDoubleSpan, 3> channels{l1, l2, l3};
    if (l1.size() != l2.size() || l1.size() != l3.size()) {
        throw std::invalid_argument("mains signaling voltage channels must match");
    }
    if (window_counts_[0] == 0) {
        window_start_ = first_sample_index;
    }
    for (std::size_t phase = 0; phase < channels.size(); ++phase) {
        for (double sample : channels[phase]) {
            if (window_counts_[phase] < window_size_) {
                windows_[phase][window_counts_[phase]++] = sample;
            }
        }
    }
}

common::AnalysisBatch MainsSignalingAnalyzer::take_records() {
    common::AnalysisBatch batch;
    if (window_counts_[0] != window_size_) {
        return batch;
    }
    const double bin_width =
        config_.sample_rate_hz / static_cast<double>(window_size_);
    for (std::size_t phase = 0; phase < 3; ++phase) {
        if (window_counts_[phase] != window_size_) {
            continue;
        }
        pqa::dsp::Spectrum spectrum =
            pqa::dsp::real_fft(common::ConstDoubleSpan(
                windows_[phase].data(),
                window_size_));
        for (double frequency : config_.mains_signaling.signaling_frequencies_hz) {
            const std::size_t bin =
                static_cast<std::size_t>(std::llround(frequency / bin_width));
            if (bin >= spectrum.bins.size()) {
                continue;
            }
            const double peak = pqa::dsp::bin_magnitude(spectrum, bin);
            batch.records.push_back(common::Record{
                common::AnalyzerId::MainsSignaling,
                common::QuantityId::MainsSignalingVoltage,
                static_cast<common::ChannelId>(phase),
                std::nullopt,
                peak / std::sqrt(2.0),
                window_start_,
                window_size_,
                common::QualityFlags::None,
                frequency
            });
        }
        window_counts_[phase] = 0;
    }
    return batch;
}

common::AnalysisBatch MainsSignalingAnalyzer::flush() {
    return {};
}

}  // namespace pqa::analysis
