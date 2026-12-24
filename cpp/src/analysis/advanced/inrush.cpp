#include "analysis/advanced/inrush.hpp"
#include "dsp/rms.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace pqa::analysis {

InrushAnalyzer::InrushAnalyzer(const common::EngineConfig& config)
    : config_(config),
      cycle_size_(std::max<std::size_t>(
          1,
          static_cast<std::size_t>(std::llround(
              config.sample_rate_hz / config.nominal_frequency_hz)))) {
    reset();
}

void InrushAnalyzer::reset() noexcept {
    completed_ = {};
    for (std::size_t phase = 0; phase < 3; ++phase) {
        current_buffers_[phase].clear();
        current_buffers_[phase].reserve(2 * cycle_size_);
        PhaseState& state = phases_[phase];
        state.capture.assign(11 * cycle_size_, 0.0);
        state.half_cycle_count = 0;
        state.capture_count = 0;
        state.capture_next = 0;
        state.active = false;
        state.extreme = 0.0;
        state.start = 0;
        state.recent.assign(2 * cycle_size_, 0.0);
    }
}

void InrushAnalyzer::process(
    common::ConstDoubleSpan i1,
    common::ConstDoubleSpan i2,
    common::ConstDoubleSpan i3,
    std::int64_t first_sample_index) {
    const std::array<common::ConstDoubleSpan, 3> currents{i1, i2, i3};
    if (i1.size() != i2.size() || i1.size() != i3.size()) {
        throw std::invalid_argument("inrush current channels must match");
    }

    for (std::size_t phase = 0; phase < currents.size(); ++phase) {
        std::vector<double>& buffer = current_buffers_[phase];
        buffer.insert(buffer.end(), currents[phase].begin(), currents[phase].end());
        PhaseState& state = phases_[phase];

        while (buffer.size() >= cycle_size_) {
            const std::size_t available =
                std::min(cycle_size_, buffer.size());
            const double rms = pqa::dsp::true_rms(
                common::ConstDoubleSpan(buffer.data(), available));
            const std::int64_t refresh_index =
                first_sample_index +
                static_cast<std::int64_t>(buffer.size() - available);

            if (!state.active &&
                rms > config_.thresholds.inrush_multiplier *
                      config_.nominal_current_arms) {
                state.active = true;
                state.start = refresh_index;
                state.extreme = rms;
                state.capture_count = 0;
                state.capture_next = 0;
            } else if (state.active) {
                state.extreme = std::max(state.extreme, rms);
                const double recovery =
                    config_.thresholds.inrush_multiplier *
                    (1.0 - config_.thresholds.hysteresis_fraction) *
                    config_.nominal_current_arms;
                if (rms < recovery) {
                    completed_.events.push_back(common::EventRecord{
                        common::EventKind::Inrush,
                        static_cast<std::uint8_t>(1U << phase),
                        state.extreme,
                        config_.nominal_current_arms,
                        state.start,
                        refresh_index,
                        common::EventStatus::Closed,
                        common::QualityFlags::None
                    });
                    completed_.captures.push_back(common::CaptureRecord{
                        common::AnalyzerId::Inrush,
                        common::EventKind::Inrush,
                        static_cast<common::ChannelId>(phase),
                        state.start - static_cast<std::int64_t>(cycle_size_),
                        state.start,
                        config_.sample_rate_hz,
                        state.capture
                    });
                    state.active = false;
                }
            }

            if (state.active) {
                for (std::size_t index = 0;
                     index < available && index < state.capture.size();
                     ++index) {
                    state.capture[state.capture_next] =
                        buffer[index];
                    state.capture_next =
                        (state.capture_next + 1) % state.capture.size();
                }
            }
            buffer.erase(buffer.begin(),
                         buffer.begin() + static_cast<std::ptrdiff_t>(
                             std::min(cycle_size_ / 2, buffer.size())));
        }
    }
}

common::AnalysisBatch InrushAnalyzer::take_events() {
    common::AnalysisBatch result = std::move(completed_);
    completed_ = {};
    return result;
}

common::AnalysisBatch InrushAnalyzer::flush() {
    common::AnalysisBatch result = take_events();
    for (std::size_t phase = 0; phase < 3; ++phase) {
        PhaseState& state = phases_[phase];
        if (state.active) {
            result.events.push_back(common::EventRecord{
                common::EventKind::Inrush,
                static_cast<std::uint8_t>(1U << phase),
                state.extreme,
                config_.nominal_current_arms,
                state.start,
                std::nullopt,
                common::EventStatus::Incomplete,
                common::QualityFlags::Incomplete
            });
            result.captures.push_back(common::CaptureRecord{
                common::AnalyzerId::Inrush,
                common::EventKind::Inrush,
                static_cast<common::ChannelId>(phase),
                state.start - static_cast<std::int64_t>(cycle_size_),
                state.start,
                config_.sample_rate_hz,
                state.capture
            });
        }
    }
    return result;
}

}  // namespace pqa::analysis
