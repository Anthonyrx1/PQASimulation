#pragma once

#include "common/types.hpp"

#include <cstddef>
#include <optional>
#include <vector>

namespace pqa::dsp {

class CycleFramer {
public:
    CycleFramer(double sample_rate_hz, double nominal_frequency_hz,
                std::size_t cycle_count);

    void reset() noexcept;
    void push(common::ConstDoubleSpan samples);
    std::optional<std::vector<double>> synchronized_window();
    double tracked_frequency_hz() const noexcept;

private:
    double sample_rate_hz_;
    double nominal_frequency_hz_;
    double tracked_frequency_hz_;
    std::size_t cycle_count_;
    std::vector<double> buffer_;
};

}  // namespace pqa::dsp
