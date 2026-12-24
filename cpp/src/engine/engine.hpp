#pragma once

#include "common/parameters.hpp"
#include "common/outputs.hpp"
#include "analysis/essential/voltage_events.hpp"
#include "analysis/advanced/flicker.hpp"
#include "analysis/advanced/transients.hpp"
#include "analysis/advanced/inrush.hpp"
#include "analysis/specialized/mains_signaling.hpp"

#include <optional>

namespace pqa::engine {

struct EngineInputBlock {
    common::ConstDoubleSpan voltage_l1;
    common::ConstDoubleSpan voltage_l2;
    common::ConstDoubleSpan voltage_l3;
    common::ConstDoubleSpan current_l1;
    common::ConstDoubleSpan current_l2;
    common::ConstDoubleSpan current_l3;
    std::optional<common::ConstDoubleSpan> neutral_current;
    double sample_rate_hz;
    std::int64_t first_sample_index;
};

class Engine {
public:
    explicit Engine(common::EngineConfig config);

    common::AnalysisBatch process_block(const EngineInputBlock& input);
    common::AnalysisBatch flush();
    void reset();

private:
    common::EngineConfig config_;
    std::optional<std::int64_t> expected_next_index_;
    pqa::analysis::VoltageEventAnalyzer voltage_events_;
    pqa::analysis::FlickerAnalyzer flicker_;
    pqa::analysis::TransientAnalyzer transients_;
    pqa::analysis::InrushAnalyzer inrush_;
    pqa::analysis::MainsSignalingAnalyzer mains_signaling_;
};

}  // namespace pqa::engine
