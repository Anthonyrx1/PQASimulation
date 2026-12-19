#include "dsp/fft.hpp"

#include <numbers>
#include <stdexcept>

namespace pqa::dsp {

Spectrum real_fft(common::ConstDoubleSpan samples) {
    if (samples.empty()) {
        throw std::invalid_argument("FFT input must not be empty");
    }
    const std::size_t size = samples.size();
    Spectrum spectrum;
    spectrum.bins.reserve(size);
    for (std::size_t k = 0; k < size; ++k) {
        std::complex<double> sum{0.0, 0.0};
        for (std::size_t n = 0; n < size; ++n) {
            const double angle =
                -2.0 * std::numbers::pi * static_cast<double>(k) *
                static_cast<double>(n) / static_cast<double>(size);
            sum += samples[n] * std::complex<double>(std::cos(angle), std::sin(angle));
        }
        spectrum.bins.push_back(sum);
    }
    return spectrum;
}

double bin_magnitude(const Spectrum& spectrum, std::size_t bin) {
    if (bin >= spectrum.bins.size()) {
        throw std::out_of_range("FFT bin index is out of range");
    }
    const double scale =
        bin == 0 || (spectrum.bins.size() % 2 == 0 && bin == spectrum.bins.size() / 2)
            ? 1.0
            : 2.0;
    return scale * std::abs(spectrum.bins[bin]) /
           static_cast<double>(spectrum.bins.size());
}

}  // namespace pqa::dsp
