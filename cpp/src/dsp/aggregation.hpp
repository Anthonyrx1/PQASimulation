#pragma once

#include "common/types.hpp"

namespace pqa::dsp {

class CompensatedSum {
public:
    void add(double value) noexcept;
    double value() const noexcept;
    void reset() noexcept;

private:
    long double sum_{0.0L};
    long double compensation_{0.0L};
};

double mean(common::ConstDoubleSpan input);

}  // namespace pqa::dsp
