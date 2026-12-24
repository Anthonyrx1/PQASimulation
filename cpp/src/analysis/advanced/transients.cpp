#include "analysis/advanced/transients.hpp"
#include "dsp/rms.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace pqa::analysis {

TransientAnalyzer::TransientAnalyzer(const common::EngineConfig& config)
    : config_(config),
      cycle_size_(std::max<std::size_t>(
          1,
          static_cast<std::size_t>(std::llround(
              config.sample_rate_hz / config.nominal_frequency_hz)))) {
    pre_trigger_size_ = cycle_size_;
    post_trigger_size_ = 2 * cycle_size_;
    reset();
}

void TransientAnalyzer::reset() noexcept {
    completed_ = {};
    for (PhaseState& state : phases_) {
        state.reference.assign(cycle_size_, 0.0);
        state.ring.assign(cycle_size_, 0.0);
        state.capture.assign(pre_trigger_size_ + post_trigger_size_, 0.0);
        state.reference_count = 0;
        state.ring_count = 0;
        state.ring_next = 0;
        state.capture_next = 0;
        state.capture_count = 0;
        state.learned = false;
        state.active = false;
        state.extreme = 0.0;
        state.start = 0;
        state.low_cycles = 0;
        state.active_cycles = 0;
    }
}

void TransientAnalyzer::process_phase(
    std::size_t phase,
    common::ConstDoubleSpan samples,
    std::int64_t first_sample_index) {
    PhaseState& state = phases_[phase];
    const double threshold =
        config_.thresholds.transient_fraction *
        config_.u_din_vrms_ln *
        std::sqrt(2.0);
    const std::array<double, 3> no = {0.0, 0.0, 0.0};
    (void)no;

    for (std::size_t index = 0; index < samples.size(); ++index) {
        const double value = samples[index];
        const std::int64_t absolute_index =
            first_sample_index + static_cast<std::int64_t>(index);

        if (state.learned) {
            const double residual =
                value - state.reference[state.ring_count % cycle_size_];
            if (state.active) {
                state.capture[state.capture_next] = value;
                state.capture_next = (state.capture_next + 1) %
                                     state.capture.size();
                if (state.capture_count < state.capture.size()) {
                    ++state.capture_count;
                }
                state.extreme = std::max(state.extreme, std::abs(residual));
                if (std::abs(residual) <= threshold) {
                    ++state.low_cycles;
                } else {
                    state.low_cycles = 0;
                }
                ++state.active_cycles;
                if (state.low_cycles >= cycle_size_ ||
                    state.active_cycles >= 10 * cycle_size_) {
                    completed_.events.push_back(common::EventRecord{
                        common::EventKind::Transient,
                        static_cast<std::uint8_t>(1U << phase),
                        state.extreme,
                        config_.u_din_vrms_ln * std::sqrt(2.0),
                        state.start,
                        absolute_index,
                        common::EventStatus::Closed,
                        common::QualityFlags::None
                    });
                    if (state.capture_count > 0) {
                        completed_.captures.push_back(common::CaptureRecord{
                            common::AnalyzerId::Transients,
                            common::EventKind::Transient,
                            static_cast<common::ChannelId>(phase),
                            state.start - static_cast<std::int64_t>(pre_trigger_size_),
                            state.start,
                            config_.sample_rate_hz,
                            state.capture
                        });
                    }
                    state.active = false;
                    state.learned = false;
                    state.reference_count = 0;
                    state.capture_count = 0;
                }
            } else if (std::abs(residual) > threshold) {
                state.active = true;
                state.extreme = std::abs(residual);
                state.start = absolute_index;
                state.low_cycles = 0;
                state.active_cycles = 0;
                state.capture_count = 0;
                state.capture_next = 0;
                std::fill(state.capture.begin(), state.capture.end(), 0.0);
            } else {
                state.reference[state.ring_count % cycle_size_] = value;
                ++state.ring_count;
            }
        } else {
            state.reference[state.reference_count % cycle_size_] = value;
            ++state.reference_count;
            if (state.reference_count >= cycle_size_) {
                state.learned = true;
            }
        }
    }
}

void TransientAnalyzer::process(
    common::ConstDoubleSpan l1,
    common::ConstDoubleSpan l2,
    common::ConstDoubleSpan l3,
    std::int64_t first_sample_index) {
    if (l1.size() != l2.size() || l1.size() != l3.size()) {
        throw std::invalid_argument("transient voltage channels must match");
    }
    process_phase(0, l1, first_sample_index);
    process_phase(1, l2, first_sample_index);
    process_phase(2, l3, first_sample_index);
}

common::AnalysisBatch TransientAnalyzer::take_events() {
    common::AnalysisBatch result = std::move(completed_);
    completed_ = {};
    return result;
}

common::AnalysisBatch TransientAnalyzer::flush() {
    common::AnalysisBatch result = take_events();
    for (std::size_t phase = 0; phase < phases_.size(); ++phase) {
        PhaseState& state = phases_[phase];
        if (state.active) {
            result.events.push_back(common::EventRecord{
                common::EventKind::Transient,
                static_cast<std::uint8_t>(1U << phase),
                state.extreme,
                config_.u_din_vrms_ln * std::sqrt(2.0),
                state.start,
                std::nullopt,
                common::EventStatus::Incomplete,
                common::QualityFlags::Incomplete
            });
            if (!state.capture.empty()) {
                result.captures.push_back(common::CaptureRecord{
                    common::AnalyzerId::Transients,
                    common::EventKind::Transient,
                    static_cast<common::ChannelId>(phase),
                    state.start - static_cast<std::int64_t>(pre_trigger_size_),
                    state.start,
                    config_.sample_rate_hz,
                    state.capture
                });
            }
            state.active = false;
        }
    }
    return result;
}

}  // namespace pqa::analysis
