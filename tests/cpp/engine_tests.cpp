#include <catch2/catch_test_macros.hpp>
#include <catch2/catch_approx.hpp>

#include "analysis/essential/harmonics.hpp"
#include "analysis/essential/unbalance.hpp"
#include "analysis/advanced/flicker.hpp"
#include "engine/engine.hpp"

#include <numbers>
#include <cmath>
#include <algorithm>
#include <vector>

using Catch::Approx;

TEST_CASE("harmonic and THD analysis recognizes fifth harmonic", "[stage-b][harmonics]") {
    constexpr std::size_t size = 1000;
    std::vector<double> samples(size);
    for (std::size_t n = 0; n < size; ++n) {
        const double t = static_cast<double>(n) / 6000.0;
        samples[n] =
            120.0 * std::sqrt(2.0) * std::sin(2.0 * std::numbers::pi * 60.0 * t) +
            12.0 * std::sqrt(2.0) * std::sin(2.0 * std::numbers::pi * 300.0 * t);
    }
    const pqa::analysis::HarmonicResult result =
        pqa::analysis::analyze_harmonics(
            std::span<const double>(samples),
            6000.0,
            60.0,
            50);

    REQUIRE(result.magnitudes[1] == Approx(169.70562748477138).epsilon(2e-3));
    REQUIRE(result.magnitudes[5] == Approx(16.970562748477138).epsilon(2e-3));
    REQUIRE(result.thd == Approx(0.10).epsilon(2e-3));
}

TEST_CASE("balanced three phase has low unbalance ratios", "[stage-b][unbalance]") {
    constexpr std::size_t size = 1000;
    std::vector<double> l1(size), l2(size), l3(size);
    for (std::size_t n = 0; n < size; ++n) {
        const double t = static_cast<double>(n) / 6000.0;
        l1[n] = 169.70562748477138 *
                std::sin(2.0 * std::numbers::pi * 60.0 * t);
        l2[n] = 169.70562748477138 *
                std::sin(2.0 * std::numbers::pi * 60.0 * t -
                         2.0 * std::numbers::pi / 3.0);
        l3[n] = 169.70562748477138 *
                std::sin(2.0 * std::numbers::pi * 60.0 * t +
                         2.0 * std::numbers::pi / 3.0);
    }
    const pqa::analysis::SymmetricalComponents components =
        pqa::analysis::analyze_voltage_unbalance(
            std::span<const double>(l1),
            std::span<const double>(l2),
            std::span<const double>(l3),
            6000.0,
            60.0);

    REQUIRE(components.positive_ratio == Approx(1.0).epsilon(2e-3));
    REQUIRE(components.negative_ratio == Approx(0.0).margin(2e-3));
    REQUIRE(components.zero_ratio == Approx(0.0).margin(2e-3));
}

TEST_CASE("engine rejects overlap and accepts forward continuity", "[stage-b][engine]") {
    pqa::common::EngineConfig config;
    config.sample_rate_hz = 6000.0;
    config.nominal_frequency_hz = 60.0;
    config.block_size = 1000;
    pqa::engine::Engine engine(config);

    std::vector<double> l1(100, 120.0), l2(100, -60.0), l3(100, -60.0);
    std::vector<double> i1(100, 10.0), i2(100, -5.0), i3(100, -5.0);
    pqa::engine::EngineInputBlock first{
        std::span<const double>(l1),
        std::span<const double>(l2),
        std::span<const double>(l3),
        std::span<const double>(i1),
        std::span<const double>(i2),
        std::span<const double>(i3),
        std::nullopt,
        6000.0,
        0
    };
    const auto output = engine.process_block(first);
    REQUIRE(output.records.size() >= 6);

    pqa::engine::EngineInputBlock overlap = first;
    overlap.first_sample_index = 50;
    REQUIRE_THROWS_AS(engine.process_block(overlap), std::invalid_argument);

    pqa::engine::EngineInputBlock gap = first;
    gap.first_sample_index = 300;
    const auto gap_output = engine.process_block(gap);
    REQUIRE(static_cast<std::uint32_t>(gap_output.flags) &
            static_cast<std::uint32_t>(pqa::common::QualityFlags::Discontinuity));
}

TEST_CASE("fundamental frequency is emitted from L1 with tracking metadata", "[stage-c][frequency]") {
    pqa::common::EngineConfig config;
    config.sample_rate_hz = 6000.0;
    config.nominal_frequency_hz = 60.0;
    config.tracking_minimum_amplitude = 12.0;
    config.block_size = 100;
    pqa::engine::Engine engine(config);

    std::vector<double> l1(1000), l2(1000), l3(1000);
    std::vector<double> i1(1000, 10.0), i2(1000, -5.0), i3(1000, -5.0);
    for (std::size_t n = 0; n < l1.size(); ++n) {
        const double t = static_cast<double>(n) / 6000.0;
        l1[n] = 169.70562748477138 * std::sin(2.0 * std::numbers::pi * 60.0 * t);
        l2[n] = 169.70562748477138 * std::sin(2.0 * std::numbers::pi * 60.0 * t - 2.0 * std::numbers::pi / 3.0);
        l3[n] = 169.70562748477138 * std::sin(2.0 * std::numbers::pi * 60.0 * t + 2.0 * std::numbers::pi / 3.0);
    }
    pqa::engine::EngineInputBlock input{
        std::span<const double>(l1),
        std::span<const double>(l2),
        std::span<const double>(l3),
        std::span<const double>(i1),
        std::span<const double>(i2),
        std::span<const double>(i3),
        std::nullopt,
        6000.0,
        0
    };
    const auto batch = engine.process_block(input);
    const auto frequency = std::find_if(
        batch.records.begin(),
        batch.records.end(),
        [](const pqa::common::Record& record) {
            return record.analyzer == pqa::common::AnalyzerId::Frequency &&
                   record.quantity == pqa::common::QuantityId::FundamentalFrequency;
        });
    REQUIRE(frequency != batch.records.end());
    REQUIRE(frequency->channel == pqa::common::ChannelId::L1);
    REQUIRE(frequency->value == Approx(60.0).epsilon(5e-2));
    REQUIRE(frequency->flags == pqa::common::QualityFlags::None);

    std::vector<double> low(1000, 1.0);
    pqa::engine::EngineInputBlock low_input = input;
    low_input.voltage_l1 = std::span<const double>(low);
    low_input.first_sample_index = 1000;
    pqa::engine::Engine engine_low(config);
    const auto low_batch = engine_low.process_block(low_input);
    const auto low_frequency = std::find_if(
        low_batch.records.begin(),
        low_batch.records.end(),
        [](const pqa::common::Record& record) {
            return record.analyzer == pqa::common::AnalyzerId::Frequency;
        });
    REQUIRE(low_frequency != low_batch.records.end());
    REQUIRE(low_frequency->flags == pqa::common::QualityFlags::TrackingLost);
}

TEST_CASE("flicker Pst equation and partial flush tagging", "[stage-c][flicker]") {
    REQUIRE(pqa::analysis::flicker_pst(0.1, 0.1, 0.1, 0.1, 0.1)
            == Approx(0.071386273190299).epsilon(1e-6));

    pqa::common::EngineConfig config;
    config.sample_rate_hz = 1000.0;
    config.nominal_frequency_hz = 60.0;
    config.u_din_vrms_ln = 120.0;
    config.flicker.pst_interval_seconds = 1.0;
    config.flicker.plt_window_seconds = 12.0;
    config.enabled_analyzers = {"FLICKER"};
    pqa::analysis::FlickerAnalyzer flicker(config, 1000.0);

    std::vector<double> voltage(500, 120.0);
    flicker.process(
        std::span<const double>(voltage),
        std::span<const double>(voltage),
        std::span<const double>(voltage),
        0);
    auto partial = flicker.flush();
    REQUIRE(partial.records.size() == 2);
    REQUIRE(partial.records[0].flags == pqa::common::QualityFlags::Incomplete);
    REQUIRE(partial.records[1].flags == pqa::common::QualityFlags::Incomplete);
}
