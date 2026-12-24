#pragma once

#include "common/parameters.hpp"
#include "common/outputs.hpp"

#include <array>
#include <vector>

namespace pqa::analysis {

class TransientAnalyzer {
public:
    TransientAnalyzer(const common::EngineConfig& config);
    void process(
        common::ConstDoubleSpan l1,
        common::ConstDoubleSpan l2,
        common::ConstDoubleSpan l3,
        std::int64_t first_sample_index);
    common::AnalysisBatch take_events();
    common::AnalysisBatch flush();
    void reset() noexcept;

private:
    struct PhaseState {
        std::vector<double> reference;
        std::vector<double> ring;
        std::vector<double> capture;
        std::size_t reference_count{0};
        std::size_t ring_count{0};
        std::size_t ring_next{0};
        std::size_t capture_next{0};
        std::size_t capture_count{0};
        bool learned{false};
        bool active{false};
        double extreme{0.0};
        std::int64_t start{0};
        std::size_t low_cycles{0};
        std::size_t active_cycles{0};
    };
    common::EngineConfig config_;
    std::array<PhaseState, 3> phases_;
    std::size_t cycle_size_;
    std::size_t pre_trigger_size_;
    std::size_t post_trigger_size_;
    common::AnalysisBatch completed_;

    void process_phase(
        std::size_t phase,
        common::ConstDoubleSpan samples,
        std::int64_t first_sample_index);
};

}  // namespace pqa::analysis
