#pragma once

#include <cstddef>
#include <cstdint>

namespace pqa::common {

struct ThresholdConfig {
    double dip_fraction{0.90};
    double swell_fraction{1.10};
    double interruption_fraction{0.10};
    double hysteresis_fraction{0.02};
};

struct EngineConfig {
    double nominal_frequency_hz{60.0};
    double u_din_vrms_ln{120.0};
    double nominal_current_arms{10.0};
    double sample_rate_hz{60000.0};
    std::size_t block_size{512};
    std::size_t h_max{50};
    double tracking_minimum_amplitude{12.0};
    double output_capacity{1000};
    ThresholdConfig thresholds{};
};

}  // namespace pqa::common
