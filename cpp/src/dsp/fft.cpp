#include "dsp/fft.hpp"

#include "pocketfft_hdronly.h"

#include <numbers>
#include <vector>
#include <stdexcept>

namespace pqa::dsp {

Spectrum real_fft(common::ConstDoubleSpan samples) {
    if (samples.empty()) {
        throw std::invalid_argument("FFT input must not be empty");
    }
    const std::size_t size = samples.size();
    Spectrum spectrum;
    spectrum.bins.reserve(size);
    spectrum.bins.resize(size / 2 + 1);
    pocketfft::shape_t shape{size};
    pocketfft::stride_t stride_in{sizeof(double)};
    pocketfft::stride_t stride_out{sizeof(std::complex<double>)};
    pocketfft::r2c(
        shape,
        stride_in,
        stride_out,
        0,
        true,
        samples.data(),
        spectrum.bins.data(),
        1.0,
        1);
    if (size > 1) {
        spectrum.bins.resize(size);
        for (std::size_t index = size / 2 + 1; index < size; ++index) {
            spectrum.bins[index] =
                std::conj(spectrum.bins[size - index]);
        }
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
