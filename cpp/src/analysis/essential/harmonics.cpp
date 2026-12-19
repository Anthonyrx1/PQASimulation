#include "analysis/essential/harmonics.hpp"

#include "dsp/fft.hpp"

#include <cmath>
#include <stdexcept>

namespace pqa::analysis {

HarmonicResult analyze_harmonics(
    common::ConstDoubleSpan samples,
    double sample_rate_hz,
    double fundamental_frequency_hz,
    std::size_t h_max) {
    if (!std::isfinite(sample_rate_hz) || sample_rate_hz <= 0.0 ||
        !std::isfinite(fundamental_frequency_hz) || fundamental_frequency_hz <= 0.0) {
        throw std::invalid_argument("invalid harmonic analysis parameters");
    }
    const pqa::dsp::Spectrum spectrum = pqa::dsp::real_fft(samples);
    const double bin_width = sample_rate_hz / static_cast<double>(samples.size());
    if (bin_width <= 0.0) {
        throw std::invalid_argument("invalid FFT bin width");
    }
    HarmonicResult result;
    result.magnitudes.fill(0.0);
    const std::size_t maximum_order =
        std::min(h_max, static_cast<std::size_t>(sample_rate_hz /
                                                 (2.0 * fundamental_frequency_hz)));
    for (std::size_t order = 1; order <= maximum_order && order < result.magnitudes.size(); ++order) {
        const double target_bin =
            static_cast<double>(order) * fundamental_frequency_hz / bin_width;
        const std::size_t center =
            static_cast<std::size_t>(std::llround(target_bin));
        double subgroup_power = 0.0;
        for (std::int64_t offset = -1; offset <= 1; ++offset) {
            const std::int64_t index =
                static_cast<std::int64_t>(center) + offset;
            if (index >= 0 &&
                static_cast<std::size_t>(index) < spectrum.bins.size()) {
                const double magnitude = pqa::dsp::bin_magnitude(
                    spectrum,
                    static_cast<std::size_t>(index));
                subgroup_power += magnitude * magnitude;
            }
        }
        result.magnitudes[order] = std::sqrt(subgroup_power);
    }

    double harmonic_power = 0.0;
    for (std::size_t order = 2; order <= maximum_order && order < result.magnitudes.size(); ++order) {
        harmonic_power += result.magnitudes[order] * result.magnitudes[order];
    }
    const double fundamental = result.magnitudes[1];
    result.thd = fundamental > 1e-12
        ? std::sqrt(harmonic_power) / fundamental
        : 0.0;
    return result;
}

common::AnalysisBatch harmonics_batch(
    common::ConstDoubleSpan samples,
    common::ChannelId channel,
    common::QuantityId value_quantity,
    common::QuantityId thd_quantity,
    double sample_rate_hz,
    double fundamental_frequency_hz,
    std::size_t h_max,
    std::int64_t start_sample_index) {
    const HarmonicResult result = analyze_harmonics(
        samples, sample_rate_hz, fundamental_frequency_hz, h_max);
    common::AnalysisBatch batch;
    for (std::size_t order = 1; order <= h_max && order < result.magnitudes.size(); ++order) {
        if (result.magnitudes[order] == 0.0) {
            continue;
        }
        batch.records.push_back(common::Record{
            common::AnalyzerId::Harmonics,
            value_quantity,
            channel,
            static_cast<std::uint32_t>(order),
            result.magnitudes[order],
            start_sample_index,
            samples.size(),
            result.magnitudes[1] <= 1e-12
                ? common::QualityFlags::LowSignal
                : common::QualityFlags::None
        });
    }
    batch.records.push_back(common::Record{
        common::AnalyzerId::Harmonics,
        thd_quantity,
        channel,
        std::nullopt,
        result.thd,
        start_sample_index,
        samples.size(),
        result.magnitudes[1] <= 1e-12
            ? common::QualityFlags::LowSignal
            : common::QualityFlags::None
    });
    return batch;
}

}  // namespace pqa::analysis
