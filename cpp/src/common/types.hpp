#pragma once

#include <cstdint>
#include <span>

namespace pqa::common {

enum class QualityFlags : std::uint32_t {
    None = 0,
    LowSignal = 1U << 0,
    Unsynchronized = 1U << 1,
    TrackingLost = 1U << 2,
    Discontinuity = 1U << 3,
    Incomplete = 1U << 4,
    DroppedRecords = 1U << 5
};

enum class ChannelId : std::uint8_t {
    L1,
    L2,
    L3,
    Neutral
};

enum class AnalyzerId : std::uint8_t {
    Rms,
    Harmonics,
    Unbalance,
    VoltageEvents,
    Frequency,
    Flicker,
    Transients,
    Inrush,
    MainsSignaling,
    PowerEnergy
};

enum class QuantityId : std::uint8_t {
    VoltageRms,
    CurrentRms,
    VoltagePeak,
    CurrentPeak,
    CrestFactor,
    FundamentalFrequency,
    HarmonicMagnitude,
    Thd,
    PositiveSequenceRatio,
    NegativeSequenceRatio,
    ZeroSequenceRatio,
    ActivePower,
    ReactivePower,
    ApparentPower,
    PowerFactor,
    DistortionPower,
    NeutralCurrentRms,
    ActiveEnergy,
    ImportEnergy,
    ExportEnergy,
    ReactiveEnergy,
    FlickerPst,
    FlickerPlt,
    MainsSignalingVoltage
};

inline constexpr QualityFlags operator|(QualityFlags lhs, QualityFlags rhs) noexcept {
    return static_cast<QualityFlags>(
        static_cast<std::uint32_t>(lhs) | static_cast<std::uint32_t>(rhs));
}

inline constexpr QualityFlags operator&(QualityFlags lhs, QualityFlags rhs) noexcept {
    return static_cast<QualityFlags>(
        static_cast<std::uint32_t>(lhs) & static_cast<std::uint32_t>(rhs));
}

using ConstDoubleSpan = std::span<const double>;

}  // namespace pqa::common
