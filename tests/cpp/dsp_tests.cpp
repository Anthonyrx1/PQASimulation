#include <catch2/catch_test_macros.hpp>
#include <catch2/catch_approx.hpp>

#include "dsp/aggregation.hpp"
#include "dsp/cycle_framer.hpp"
#include "dsp/fft.hpp"
#include "dsp/frequency.hpp"
#include "dsp/resampler.hpp"
#include "dsp/rms.hpp"
#include "dsp/window.hpp"

#include <array>
#include <numbers>
#include <vector>

using Catch::Approx;

TEST_CASE("true RMS, peak and crest factor are analytic", "[dsp][rms]") {
    std::array<double, 4> samples{1.0, -1.0, 1.0, -1.0};
    const pqa::dsp::RmsResult result =
        pqa::dsp::analyze_rms(std::span<const double>(samples));

    REQUIRE(result.rms == Approx(1.0).epsilon(1e-12));
    REQUIRE(result.peak == Approx(1.0).epsilon(1e-12));
    REQUIRE(result.minimum == Approx(-1.0).epsilon(1e-12));
    REQUIRE(result.crest_factor == Approx(1.0).epsilon(1e-12));
}

TEST_CASE("rectangular FFT reports a coherent sine amplitude", "[dsp][fft]") {
    constexpr std::size_t size = 1000;
    std::vector<double> samples(size);
    for (std::size_t n = 0; n < size; ++n) {
        samples[n] = 169.70562748477138 *
                     std::sin(2.0 * std::numbers::pi * 10.0 *
                              static_cast<double>(n) / static_cast<double>(size));
    }

    const pqa::dsp::Spectrum spectrum =
        pqa::dsp::real_fft(std::span<const double>(samples));
    REQUIRE(pqa::dsp::bin_magnitude(spectrum, 10) ==
            Approx(169.70562748477138).epsilon(2e-3));
    REQUIRE(pqa::dsp::bin_magnitude(spectrum, 9) < 1e-6);
}

TEST_CASE("frequency estimate tracks coherent fundamental", "[dsp][frequency]") {
    constexpr std::size_t size = 6000;
    std::vector<double> samples(size);
    for (std::size_t n = 0; n < size; ++n) {
        samples[n] = 169.70562748477138 *
                     std::sin(2.0 * std::numbers::pi * 60.0 *
                              static_cast<double>(n) / 60000.0);
    }

    const pqa::dsp::FrequencyEstimate estimate =
        pqa::dsp::estimate_frequency(
            std::span<const double>(samples),
            60000.0,
            60.0,
            12.0);
    REQUIRE(estimate.locked);
    REQUIRE(estimate.frequency_hz == Approx(60.0).epsilon(1e-3));
}

TEST_CASE("linear resampler preserves endpoints", "[dsp][resampler]") {
    std::vector<double> input{0.0, 1.0, 2.0};
    std::vector<double> output;
    pqa::dsp::resample_linear(
        std::span<const double>(input),
        5,
        output);
    REQUIRE(output.size() == 5);
    REQUIRE(output[0] == Approx(0.0));
    REQUIRE(output[2] == Approx(1.0));
    REQUIRE(output[4] == Approx(2.0));
}

TEST_CASE("compensated sum and mean are stable", "[dsp][aggregation]") {
    pqa::dsp::CompensatedSum sum;
    sum.add(1.0);
    sum.add(-1.0);
    sum.add(1e-12);
    REQUIRE(sum.value() == Approx(1e-12).epsilon(1e-20));

    std::array<double, 3> values{1.0, 2.0, 3.0};
    REQUIRE(pqa::dsp::mean(std::span<const double>(values)) ==
            Approx(2.0).epsilon(1e-12));
}

TEST_CASE("cycle framer waits for a complete nominal window", "[dsp][framing]") {
    pqa::dsp::CycleFramer framer(60000.0, 60.0, 12);
    std::vector<double> partial(11999, 1.0);
    framer.push(std::span<const double>(partial));
    REQUIRE_FALSE(framer.synchronized_window().has_value());

    std::vector<double> remaining(1, 1.0);
    framer.push(std::span<const double>(remaining));
    const auto window = framer.synchronized_window();
    REQUIRE(window.has_value());
    REQUIRE(window->size() == 12000);
}
