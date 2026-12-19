#include "analysis/essential/unbalance.hpp"

#include "dsp/fft.hpp"

#include <cmath>
#include <complex>
#include <numbers>
#include <stdexcept>

namespace pqa::analysis {

SymmetricalComponents analyze_voltage_unbalance(
    common::ConstDoubleSpan l1,
    common::ConstDoubleSpan l2,
    common::ConstDoubleSpan l3,
    double sample_rate_hz,
    double fundamental_frequency_hz) {
    if (l1.size() != l2.size() || l1.size() != l3.size()) {
        throw std::invalid_argument("three-phase lengths must match");
    }
    const pqa::dsp::Spectrum s1 = pqa::dsp::real_fft(l1);
    const pqa::dsp::Spectrum s2 = pqa::dsp::real_fft(l2);
    const pqa::dsp::Spectrum s3 = pqa::dsp::real_fft(l3);
    const double bin_width = sample_rate_hz / static_cast<double>(l1.size());
    const std::size_t bin =
        static_cast<std::size_t>(std::llround(fundamental_frequency_hz / bin_width));

    if (bin >= s1.bins.size()) {
        return SymmetricalComponents{0.0, 0.0, 0.0};
    }
    const double scale = 2.0 / static_cast<double>(l1.size());
    const std::complex<double> a1 = s1.bins[bin] * scale;
    const std::complex<double> a2 = s2.bins[bin] * scale;
    const std::complex<double> a3 = s3.bins[bin] * scale;
    const std::complex<double> a =
        std::complex<double>(std::cos(2.0 * std::numbers::pi / 3.0),
                             std::sin(2.0 * std::numbers::pi / 3.0));

    const std::complex<double> zero = (a1 + a2 + a3) / 3.0;
    const std::complex<double> positive = (a1 + a * a2 + (a * a) * a3) / 3.0;
    const std::complex<double> negative = (a1 + (a * a) * a2 + a * a3) / 3.0;
    const double positive_magnitude = std::abs(positive);
    if (positive_magnitude <= 1e-12) {
        return SymmetricalComponents{0.0, 0.0, 0.0};
    }
    return SymmetricalComponents{
        1.0,
        std::abs(negative) / positive_magnitude,
        std::abs(zero) / positive_magnitude
    };
}

}  // namespace pqa::analysis
