#pragma once

#include "common/outputs.hpp"
#include "common/parameters.hpp"

#include <optional>

namespace pqa::analysis {

class VoltageEventAnalyzer {
public:
    VoltageEventAnalyzer(double nominal_frequency_hz,
                         double sample_rate_hz,
                         common::ThresholdConfig thresholds,
                         double u_din);

    void reset() noexcept;
    void process(common::ConstDoubleSpan l1,
                 common::ConstDoubleSpan l2,
                 common::ConstDoubleSpan l3,
                 std::int64_t first_sample_index);
    common::AnalysisBatch flush();
    common::AnalysisBatch take_events();

private:
    struct OpenEvent {
        common::EventKind kind;
        std::uint8_t affected_channels;
        double extreme;
        double reference;
        std::int64_t start;
    };

    double nominal_frequency_hz_;
    double sample_rate_hz_;
    common::ThresholdConfig thresholds_;
    double u_din_;
    std::int64_t next_sample_index_{0};
    std::size_t refresh_stride_{0};
    std::vector<double> l1_;
    std::vector<double> l2_;
    std::vector<double> l3_;
    std::optional<OpenEvent> open_event_;
    common::AnalysisBatch completed_events_;

    void refresh(std::int64_t refresh_index);
};

}  // namespace pqa::analysis
