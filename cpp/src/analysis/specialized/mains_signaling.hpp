#pragma once

#include "common/parameters.hpp"
#include "common/outputs.hpp"

#include <array>
#include <vector>

namespace pqa::analysis {

class MainsSignalingAnalyzer {
public:
    MainsSignalingAnalyzer(const common::EngineConfig& config);
    void process(
        common::ConstDoubleSpan l1,
        common::ConstDoubleSpan l2,
        common::ConstDoubleSpan l3,
        std::int64_t first_sample_index);
    common::AnalysisBatch take_records();
    common::AnalysisBatch flush();
    void reset() noexcept;

private:
    common::EngineConfig config_;
    std::size_t window_size_;
    std::array<std::vector<double>, 3> windows_;
    std::array<std::size_t, 3> window_counts_{};
    std::int64_t window_start_{0};
};

}  // namespace pqa::analysis
