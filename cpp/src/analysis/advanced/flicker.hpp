#pragma once

#include "common/parameters.hpp"
#include "common/outputs.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <vector>

namespace pqa::analysis {

struct FlickerResult {
    double p_inst;
    double p_st;
    double p_lt;
};

double flicker_percentile(
    const std::array<std::uint64_t, 1001>& cumulative_bins,
    double bin_resolution,
    double exceedance_probability);

double flicker_pst(
    double p01,
    double p1,
    double p3,
    double p10,
    double p50) noexcept;

class FlickerAnalyzer {
public:
    FlickerAnalyzer(
        common::EngineConfig config,
        double sample_rate_hz);

    common::AnalysisBatch process(
        common::ConstDoubleSpan voltage_l1,
        common::ConstDoubleSpan voltage_l2,
        common::ConstDoubleSpan voltage_l3,
        std::int64_t start_sample_index);

    common::AnalysisBatch flush();
    void reset();

private:
    common::EngineConfig config_;
    double sample_rate_hz_;
    double smoothing_alpha_;
    double p_inst_[3]{};
    double elapsed_seconds_{0.0};
    std::int64_t start_sample_index_{0};
    std::array<std::uint64_t, 1001> histogram_{}; // 1001 cumulative boundaries
    std::uint64_t histogram_count_{0};
    std::array<double, 12> p_st_ring_{};
    std::size_t p_st_ring_count_{0};
    std::size_t p_st_ring_next_{0};
    std::size_t completed_intervals_{0};
    std::optional<double> latest_p_st_;

    void add_p_inst(double p_inst) noexcept;
    common::AnalysisBatch complete_window(bool complete);
};

}  // namespace pqa::analysis
