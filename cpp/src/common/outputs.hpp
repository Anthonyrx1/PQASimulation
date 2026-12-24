#pragma once

#include "common/types.hpp"

#include <cstddef>
#include <cstdint>
#include <optional>
#include <vector>

namespace pqa::common {

enum class EventKind : std::uint8_t {
    Dip,
    Swell,
    Interruption,
    Transient,
    Inrush
};

struct Record {
    AnalyzerId analyzer;
    QuantityId quantity;
    ChannelId channel;
    std::optional<std::uint32_t> harmonic_order;
    double value;
    std::int64_t global_start_sample_index;
    std::size_t sample_count;
    QualityFlags flags;
    std::optional<double> frequency_hz{std::nullopt};
};

struct CaptureRecord {
    AnalyzerId analyzer;
    EventKind kind;
    ChannelId channel;
    std::int64_t start_sample_index;
    std::int64_t trigger_sample_index;
    double sample_rate;
    std::vector<double> samples;
};


enum class EventStatus : std::uint8_t {
    Open,
    Closed,
    Incomplete
};

struct EventRecord {
    EventKind kind;
    std::uint8_t affected_channels;
    double extreme_value;
    double reference_value;
    std::int64_t start_sample_index;
    std::optional<std::int64_t> end_sample_index;
    EventStatus status;
    QualityFlags flags;
};

struct AnalysisBatch {
    std::vector<Record> records;
    std::vector<EventRecord> events;
    std::uint64_t dropped_records{0};
    QualityFlags flags{QualityFlags::None};
    std::vector<CaptureRecord> captures;
};

}  // namespace pqa::common
