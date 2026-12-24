#include "engine/engine.hpp"

#include "analysis/essential/harmonics.hpp"
#include "analysis/essential/unbalance.hpp"
#include "analysis/essential/unbalance.hpp"
#include "analysis/essential/volts_amps_hertz.hpp"
#include "analysis/advanced/power_energy.hpp"

#include <array>
#include <cmath>
#include <stdexcept>
#include <string>
#include <algorithm>

namespace pqa::engine {

namespace {
bool analyzer_enabled(const common::EngineConfig& config, const char* name) {
    if (config.enabled_analyzers.empty()) {
        return true;
    }
    return std::find(
        config.enabled_analyzers.begin(),
        config.enabled_analyzers.end(),
        std::string(name)) != config.enabled_analyzers.end();
}
} // namespace

Engine::Engine(common::EngineConfig config)
    : config_(config),
      voltage_events_(
          config.nominal_frequency_hz,
          config.sample_rate_hz,
          config.thresholds,
          config.u_din_vrms_ln),
      flicker_(config, config.sample_rate_hz),
      transients_(config),
      inrush_(config),
      mains_signaling_(config) {
    if (!std::isfinite(config.sample_rate_hz) || config.sample_rate_hz <= 0.0 ||
        !std::isfinite(config.nominal_frequency_hz) ||
        config.nominal_frequency_hz <= 0.0 ||
        !std::isfinite(config.u_din_vrms_ln) ||
        config.u_din_vrms_ln <= 0.0 ||
        config.block_size == 0) {
        throw std::invalid_argument("invalid engine configuration");
    }
    if (config.h_max > 50) {
        throw std::invalid_argument("h_max must not exceed 50");
    }
    const double nyquist = config.sample_rate_hz / 2.0;
    if (static_cast<double>(config.h_max) * config.nominal_frequency_hz > nyquist) {
        throw std::invalid_argument("harmonic maximum exceeds Nyquist");
    }
}

common::AnalysisBatch Engine::process_block(const EngineInputBlock& input) {
    if (input.sample_rate_hz != config_.sample_rate_hz) {
        throw std::invalid_argument("block sample rate differs from engine configuration");
    }
    if (input.first_sample_index < 0) {
        throw std::invalid_argument("first_sample_index must be non-negative");
    }
    const std::array<common::ConstDoubleSpan, 6> channels{
        input.voltage_l1, input.voltage_l2, input.voltage_l3,
        input.current_l1, input.current_l2, input.current_l3
    };
    const std::size_t size = channels[0].size();
    if (size == 0) {
        throw std::invalid_argument("input block must not be empty");
    }
    for (const common::ConstDoubleSpan channel : channels) {
        if (channel.size() != size) {
            throw std::invalid_argument("all input channels must have matching lengths");
        }
    }

    common::AnalysisBatch batch;
    if (expected_next_index_.has_value() &&
        input.first_sample_index < *expected_next_index_) {
        throw std::invalid_argument("overlap or backward sample index");
    }
    if (expected_next_index_.has_value() &&
        input.first_sample_index > *expected_next_index_) {
        batch.flags = batch.flags | common::QualityFlags::Discontinuity;
        reset();
        voltage_events_.reset();
    }

    batch.records.reserve(static_cast<std::size_t>(config_.output_capacity));

    if (analyzer_enabled(config_, "VOLTS_AMPS_HERTZ")) {
        common::AnalysisBatch electrical = pqa::analysis::volts_amps_hertz_batch(
            input.voltage_l1, input.voltage_l2, input.voltage_l3,
            input.current_l1, input.current_l2, input.current_l3,
            config_.sample_rate_hz,
            config_.nominal_frequency_hz,
            config_.tracking_minimum_amplitude,
            input.first_sample_index);
        batch.records.insert(batch.records.end(),
                             electrical.records.begin(), electrical.records.end());
    }

    if (analyzer_enabled(config_, "UNBALANCE")) {
        const pqa::analysis::SymmetricalComponents unbalance =
            pqa::analysis::analyze_voltage_unbalance(
                input.voltage_l1,
                input.voltage_l2,
                input.voltage_l3,
                config_.sample_rate_hz,
                config_.nominal_frequency_hz);
        batch.records.push_back(common::Record{
        common::AnalyzerId::Unbalance,
        common::QuantityId::NegativeSequenceRatio,
        common::ChannelId::L1,
        std::nullopt,
        unbalance.negative_ratio,
        input.first_sample_index,
        size,
        common::QualityFlags::None
        });
        batch.records.push_back(common::Record{
        common::AnalyzerId::Unbalance,
        common::QuantityId::ZeroSequenceRatio,
        common::ChannelId::L1,
        std::nullopt,
        unbalance.zero_ratio,
        input.first_sample_index,
        size,
        common::QualityFlags::None
        });
    }

    if (analyzer_enabled(config_, "HARMONICS")) {
        common::AnalysisBatch voltage_harmonics =
            pqa::analysis::harmonics_batch(
            input.voltage_l1,
            common::ChannelId::L1,
            common::QuantityId::HarmonicMagnitude,
            common::QuantityId::Thd,
            config_.sample_rate_hz,
            config_.nominal_frequency_hz,
            config_.h_max,
            input.first_sample_index);
        batch.records.insert(
        batch.records.end(),
        voltage_harmonics.records.begin(),
            voltage_harmonics.records.end());
    }

    if (analyzer_enabled(config_, "POWER_ENERGY")) {
        common::AnalysisBatch power =
        pqa::analysis::power_energy_batch(
            input.voltage_l1,
            input.voltage_l2,
            input.voltage_l3,
            input.current_l1,
            input.current_l2,
            input.current_l3,
            config_.sample_rate_hz,
            config_.nominal_frequency_hz,
            input.first_sample_index);
        batch.records.insert(
        batch.records.end(),
        power.records.begin(),
            power.records.end());
    }

    if (analyzer_enabled(config_, "VOLTAGE_EVENTS")) {
        voltage_events_.process(
            input.voltage_l1, input.voltage_l2, input.voltage_l3,
            input.first_sample_index);
        common::AnalysisBatch voltage_event_output = voltage_events_.take_events();
        batch.events.insert(batch.events.end(),
                            voltage_event_output.events.begin(),
                            voltage_event_output.events.end());
    }

    if (analyzer_enabled(config_, "FLICKER")) {
        common::AnalysisBatch flicker_output = flicker_.process(
            input.voltage_l1,
            input.voltage_l2,
            input.voltage_l3,
            input.first_sample_index);
        batch.records.insert(
            batch.records.end(),
            flicker_output.records.begin(),
            flicker_output.records.end());
    }

    if (analyzer_enabled(config_, "TRANSIENTS")) {
        common::AnalysisBatch transient_output =
            transients_.take_events();
        transients_.process(
            input.voltage_l1,
            input.voltage_l2,
            input.voltage_l3,
            input.first_sample_index);
        transient_output = transients_.take_events();
        batch.events.insert(
            batch.events.end(),
            transient_output.events.begin(),
            transient_output.events.end());
        batch.captures.insert(
            batch.captures.end(),
            transient_output.captures.begin(),
            transient_output.captures.end());
    }
    if (analyzer_enabled(config_, "INRUSH")) {
        inrush_.process(
            input.current_l1,
            input.current_l2,
            input.current_l3,
            input.first_sample_index);
        common::AnalysisBatch inrush_output = inrush_.take_events();
        batch.events.insert(
            batch.events.end(),
            inrush_output.events.begin(),
            inrush_output.events.end());
        batch.captures.insert(
            batch.captures.end(),
            inrush_output.captures.begin(),
            inrush_output.captures.end());
    }
    if (analyzer_enabled(config_, "MAINS_SIGNALING")) {
        mains_signaling_.process(
            input.voltage_l1,
            input.voltage_l2,
            input.voltage_l3,
            input.first_sample_index);
        common::AnalysisBatch signaling = mains_signaling_.take_records();
        batch.records.insert(
            batch.records.end(),
            signaling.records.begin(),
            signaling.records.end());
    }

    if (batch.records.size() >
        static_cast<std::size_t>(config_.output_capacity)) {
        batch.dropped_records =
            batch.records.size() -
            static_cast<std::size_t>(config_.output_capacity);
        batch.records.resize(
            static_cast<std::size_t>(config_.output_capacity));
        batch.flags =
            batch.flags | common::QualityFlags::DroppedRecords;
    }

    expected_next_index_ =
        input.first_sample_index + static_cast<std::int64_t>(size);
    return batch;
}

common::AnalysisBatch Engine::flush() {
    common::AnalysisBatch batch = voltage_events_.flush();
    if (analyzer_enabled(config_, "FLICKER")) {
        common::AnalysisBatch flicker = flicker_.flush();
        batch.records.insert(
            batch.records.end(),
            flicker.records.begin(),
            flicker.records.end());
        batch.events.insert(
            batch.events.end(),
            flicker.events.begin(),
            flicker.events.end());
        batch.dropped_records += flicker.dropped_records;
        batch.flags = batch.flags | flicker.flags;
    }
    if (analyzer_enabled(config_, "TRANSIENTS")) {
        common::AnalysisBatch transient = transients_.flush();
        batch.events.insert(batch.events.end(), transient.events.begin(), transient.events.end());
        batch.captures.insert(batch.captures.end(), transient.captures.begin(), transient.captures.end());
    }
    if (analyzer_enabled(config_, "INRUSH")) {
        common::AnalysisBatch inrush = inrush_.flush();
        batch.events.insert(batch.events.end(), inrush.events.begin(), inrush.events.end());
        batch.captures.insert(batch.captures.end(), inrush.captures.begin(), inrush.captures.end());
    }
    if (analyzer_enabled(config_, "MAINS_SIGNALING")) {
        mains_signaling_.flush();
    }
    return batch;
}

void Engine::reset() {
    expected_next_index_.reset();
    voltage_events_.reset();
    flicker_.reset();
    transients_.reset();
    inrush_.reset();
    mains_signaling_.reset();
}

}  // namespace pqa::engine
