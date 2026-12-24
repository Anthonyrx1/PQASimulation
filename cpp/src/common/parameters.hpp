#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace pqa::common {

struct ThresholdConfig {
    double dip_fraction{0.90};
    double swell_fraction{1.10};
    double interruption_fraction{0.10};
    double hysteresis_fraction{0.02};
    double transient_fraction{0.20};
    double inrush_multiplier{2.0};
};

struct FlickerConfig {
    // The standard observation window is 600 s. Shorter values are diagnostic.
    double pst_interval_seconds{600.0};
    double plt_window_seconds{7200.0};
    double nominal_voltage_v{120.0};
    double nominal_frequency_hz{60.0};
};

struct MainsSignalingConfig {
    std::vector<double> signaling_frequencies_hz{1000.0};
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
    FlickerConfig flicker{};
    MainsSignalingConfig mains_signaling{};
    std::vector<std::string> enabled_analyzers{};
};

}  // namespace pqa::common
