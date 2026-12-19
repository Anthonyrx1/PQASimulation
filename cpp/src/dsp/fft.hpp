#pragma once

#include "common/types.hpp"

#include <complex>
#include <vector>

namespace pqa::dsp {

struct Spectrum {
    std::vector<std::complex<double>> bins;
};

Spectrum real_fft(common::ConstDoubleSpan samples);
double bin_magnitude(const Spectrum& spectrum, std::size_t bin);

}  // namespace pqa::dsp
