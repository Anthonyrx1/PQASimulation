#include "analysis/advanced/flicker.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <array>

namespace pqa::analysis {

namespace {
constexpr std::size_t kHistogramBins = 1000;
constexpr double kHistogramResolution = 0.01;
constexpr double kHistogramMaximum = 10.0;

std::uint64_t percentile_boundary(
    const std::array<std::uint64_t, 1001>& cumulative,
    double probability) {
    if (probability < 0.0 || probability > 1.0) {
        throw std::invalid_argument("percentile probability must be within [0, 1]");
    }
    const std::uint64_t total = cumulative[kHistogramBins];
    if (total == 0) {
        return 0;
    }
    const double target = probability * static_cast<double>(total);
    for (std::size_t index = 0; index <= kHistogramBins; ++index) {
        if (static_cast<double>(cumulative[index]) >= target) {
            return static_cast<std::uint64_t>(index);
        }
    }
    return kHistogramBins;
}
} // namespace

double flicker_percentile(
    const std::array<std::uint64_t, 1001>& cumulative_bins,
    double bin_resolution,
    double exceedance_probability) {
    if (bin_resolution <= 0.0) {
        throw std::invalid_argument("bin resolution must be positive");
    }
    const std::uint64_t total = cumulative_bins[kHistogramBins];
    if (total == 0) {
        return 0.0;
    }
    // The requested percentile is the probability of exceeding the
    // returned flicker value. Linear interpolation is an implementation choice.
    const double fraction = 1.0 - exceedance_probability;
    if (fraction <= 0.0) {
        return 0.0;
    }
    if (fraction >= 1.0) {
        return static_cast<double>(percentile_boundary(cumulative_bins, 1.0)) *
               bin_resolution;
    }
    const std::uint64_t lower = percentile_boundary(
        cumulative_bins,
        fraction);
    const std::uint64_t upper = std::min<std::uint64_t>(
        lower + 1,
        kHistogramBins);
    return (static_cast<double>(lower) +
            static_cast<double>(upper - lower) * 0.5) *
           bin_resolution;
}

double flicker_pst(
    double p01,
    double p1,
    double p3,
    double p10,
    double p50) noexcept {
    // IEC 61000-4-15 Pst percentile equation.
    return std::sqrt(
        0.0314 * p01 * p01 +
        0.0525 * p1 * p1 +
        0.0657 * p3 * p3 +
        0.28 * p10 * p10 +
        0.08 * p50 * p50);
}

FlickerAnalyzer::FlickerAnalyzer(
    common::EngineConfig config,
    double sample_rate_hz)
    : config_(config),
      sample_rate_hz_(sample_rate_hz),
      smoothing_alpha_(1.0 -
          std::exp(-1.0 /
              (sample_rate_hz * 0.300))) {
    if (!std::isfinite(sample_rate_hz) || sample_rate_hz <= 0.0) {
        throw std::invalid_argument("invalid flicker sample rate");
    }
    if (!std::isfinite(config.flicker.pst_interval_seconds) ||
        config.flicker.pst_interval_seconds <= 0.0 ||
        !std::isfinite(config.flicker.plt_window_seconds) ||
        config.flicker.plt_window_seconds <= 0.0) {
        throw std::invalid_argument("invalid flicker interval configuration");
    }
    if ((config.flicker.nominal_voltage_v != 120.0 ||
         config.flicker.nominal_frequency_hz != 60.0) &&
        (config.flicker.nominal_voltage_v != 230.0 ||
         config.flicker.nominal_frequency_hz != 50.0)) {
        throw std::invalid_argument(
            "flicker supports only 120 V/60 Hz or 230 V/50 Hz operating models");
    }
    reset();
}

void FlickerAnalyzer::reset() {
    elapsed_seconds_ = 0.0;
    start_sample_index_ = 0;
    histogram_ = {};
    histogram_count_ = 0;
    p_st_ring_ = {};
    p_st_ring_count_ = 0;
    p_st_ring_next_ = 0;
    completed_intervals_ = 0;
    latest_p_st_.reset();
    p_inst_[0] = 0.0;
    p_inst_[1] = 0.0;
    p_inst_[2] = 0.0;
}

common::AnalysisBatch FlickerAnalyzer::process(
    common::ConstDoubleSpan voltage_l1,
    common::ConstDoubleSpan voltage_l2,
    common::ConstDoubleSpan voltage_l3,
    std::int64_t start_sample_index) {
    if (voltage_l1.size() != voltage_l2.size() ||
        voltage_l1.size() != voltage_l3.size() ||
        voltage_l1.empty()) {
        throw std::invalid_argument("flicker voltage channels must match and not be empty");
    }
    if (completed_intervals_ == 0 && start_sample_index_ == 0) {
        start_sample_index_ = start_sample_index;
    }
    common::AnalysisBatch batch;

    const double nominal = config_.flicker.nominal_voltage_v;
    for (std::size_t index = 0; index < voltage_l1.size(); ++index) {
        const std::array<double, 3> normalized{
            voltage_l1[index] / nominal,
            voltage_l2[index] / nominal,
            voltage_l3[index] / nominal,
        };
        double phase_sum = 0.0;
        for (std::size_t phase = 0; phase < 3; ++phase) {
            // Block 2: square normalized voltage and remove DC.
            const double demodulated = normalized[phase] * normalized[phase];
            const double fluctuation =
                demodulated - config_.flicker.nominal_voltage_v /
                                  config_.flicker.nominal_voltage_v;

            // Block 3 is explicitly unresolved. No IEC weighting coefficients
            // are substituted here: the standard calibration constants are
            // unavailable in this repository or verified public reference.
            const double weighted = fluctuation;

            // Block 4: square and smooth with the 300 ms first-order response.
            const double instant = weighted * weighted;
            p_inst_[phase] =
                (smoothing_alpha_ * instant) +
                ((1.0 - smoothing_alpha_) * p_inst_[phase]);
            phase_sum += p_inst_[phase];
        }
        add_p_inst(phase_sum / 3.0);
        elapsed_seconds_ += 1.0 / sample_rate_hz_;
        if (elapsed_seconds_ >= config_.flicker.pst_interval_seconds) {
            common::AnalysisBatch completed = complete_window(true);
            batch.records.insert(
                batch.records.end(),
                completed.records.begin(),
                completed.records.end());
            elapsed_seconds_ = 0.0;
        }
    }
    return batch;
}

void FlickerAnalyzer::add_p_inst(double p_inst) noexcept {
    histogram_count_++;
    if (histogram_count_ == 0) {
        histogram_count_ = 1;
    }
    if (p_inst < 0.0) {
        p_inst = 0.0;
    }
    if (p_inst > kHistogramMaximum) {
        p_inst = kHistogramMaximum;
    }
    const std::size_t bin =
        std::min(kHistogramBins - 1,
                 static_cast<std::size_t>(p_inst / kHistogramResolution));
    histogram_[bin]++;
}

common::AnalysisBatch FlickerAnalyzer::complete_window(bool complete) {
    common::AnalysisBatch batch;
    std::array<std::uint64_t, 1001> cumulative{};
    std::uint64_t total = 0;
    for (std::size_t index = 0; index < kHistogramBins; ++index) {
        total += histogram_[index];
        cumulative[index] = total;
    }
    cumulative[kHistogramBins] = total;

    const double p01 = flicker_percentile(cumulative, kHistogramResolution, 0.001);
    const double p1 = flicker_percentile(cumulative, kHistogramResolution, 0.01);
    const double p3 = flicker_percentile(cumulative, kHistogramResolution, 0.03);
    const double p10 = flicker_percentile(cumulative, kHistogramResolution, 0.10);
    const double p50 = flicker_percentile(cumulative, kHistogramResolution, 0.50);
    const double pst = flicker_pst(p01, p1, p3, p10, p50);
    latest_p_st_ = pst;

    p_st_ring_[p_st_ring_next_] = pst;
    p_st_ring_next_ = (p_st_ring_next_ + 1) % p_st_ring_.size();
    if (p_st_ring_count_ < p_st_ring_.size()) {
        ++p_st_ring_count_;
    }
    ++completed_intervals_;

    double p_lt = 0.0;
    if (p_st_ring_count_ > 0) {
        long double sum = 0.0L;
        for (std::size_t index = 0; index < p_st_ring_count_; ++index) {
            const double value = p_st_ring_[index];
            sum += static_cast<long double>(value) *
                   static_cast<long double>(value) *
                   static_cast<long double>(value);
        }
        p_lt = static_cast<double>(
            std::cbrt(sum / static_cast<long double>(p_st_ring_count_)));
    }

    const common::QualityFlags window_flags =
        complete
            ? common::QualityFlags::None
            : common::QualityFlags::Incomplete;
    batch.records.reserve(2);
    batch.records.push_back(common::Record{
        common::AnalyzerId::Flicker,
        common::QuantityId::FlickerPst,
        common::ChannelId::L1,
        std::nullopt,
        pst,
        start_sample_index_,
        complete
            ? static_cast<std::size_t>(config_.flicker.pst_interval_seconds *
                                       sample_rate_hz_)
            : static_cast<std::size_t>(elapsed_seconds_ * sample_rate_hz_),
        window_flags
    });
    batch.records.push_back(common::Record{
        common::AnalyzerId::Flicker,
        common::QuantityId::FlickerPlt,
        common::ChannelId::L1,
        std::nullopt,
        p_lt,
        start_sample_index_,
        complete
            ? static_cast<std::size_t>(config_.flicker.pst_interval_seconds *
                                       sample_rate_hz_)
            : static_cast<std::size_t>(elapsed_seconds_ * sample_rate_hz_),
        window_flags
    });
    histogram_ = {};
    histogram_count_ = 0;
    return batch;
}

common::AnalysisBatch FlickerAnalyzer::flush() {
    if (elapsed_seconds_ <= 0.0 && !latest_p_st_.has_value()) {
        return {};
    }
    if (elapsed_seconds_ >= config_.flicker.pst_interval_seconds) {
        return complete_window(true);
    }
    return complete_window(false);
}

} // namespace pqa::analysis
