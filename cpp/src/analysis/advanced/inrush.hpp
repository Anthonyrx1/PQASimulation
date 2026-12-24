#pragma once

#include "common/parameters.hpp"
#include "common/outputs.hpp"

#include <array>
#include <cstddef>
#include <vector>

namespace pqa::analysis {

class InrushAnalyzer {
public:
    InrushAnalyzer(const common::EngineConfig& config);
    void process(
        common::ConstDoubleSpan i1,
        common::ConstDoubleSpan i2,
        common::ConstDoubleSpan i3,
        std::int64_t first_sample_index);
    common::AnalysisBatch take_events();
    common::AnalysisBatch flush();
    void reset() noexcept;

private:
    struct PhaseState {
        std::array<double, 3> half_cycle{};
        std::vector<double> capture;
        std::size_t half_cycle_count{0};
        std::size_t capture_count{0};
        std::size_t capture_next{0};
        bool active{false};
        double extreme{0.0};
        std::int64_t start{0};
        std::vector<double> recent;
    };
    common::EngineConfig config_;
    std::size_t cycle_size_;
    std::array<std::vector<double>, 3> current_buffers_;
    std::array<PhaseState, 3> phases_;
    common::AnalysisBatch completed_;
};

}  // namespace pqa::analysis
