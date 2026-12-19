#include "analysis/essential/voltage_events.hpp"

#include "dsp/rms.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>

namespace pqa::analysis {

VoltageEventAnalyzer::VoltageEventAnalyzer(
    double nominal_frequency_hz,
    double sample_rate_hz,
    common::ThresholdConfig thresholds,
    double u_din)
    : nominal_frequency_hz_(nominal_frequency_hz),
      sample_rate_hz_(sample_rate_hz),
      thresholds_(thresholds),
      u_din_(u_din) {
    if (!std::isfinite(nominal_frequency_hz_) || nominal_frequency_hz_ <= 0.0 ||
        !std::isfinite(sample_rate_hz_) || sample_rate_hz_ <= 0.0 ||
        !std::isfinite(u_din_) || u_din_ <= 0.0) {
        throw std::invalid_argument("invalid voltage event parameters");
    }
    refresh_stride_ = static_cast<std::size_t>(std::llround(
        sample_rate_hz_ / nominal_frequency_hz_ / 2.0));
    if (refresh_stride_ == 0) {
        throw std::invalid_argument("sample rate is too low for voltage events");
    }
}

void VoltageEventAnalyzer::reset() noexcept {
    next_sample_index_ = 0;
    l1_.clear();
    l2_.clear();
    l3_.clear();
    open_event_.reset();
    completed_events_ = common::AnalysisBatch{};
}

void VoltageEventAnalyzer::process(
    common::ConstDoubleSpan l1,
    common::ConstDoubleSpan l2,
    common::ConstDoubleSpan l3,
    std::int64_t first_sample_index) {
    if (l1.size() != l2.size() || l1.size() != l3.size()) {
        throw std::invalid_argument("three-phase voltage lengths must match");
    }
    l1_.insert(l1_.end(), l1.begin(), l1.end());
    l2_.insert(l2_.end(), l2.begin(), l2.end());
    l3_.insert(l3_.end(), l3.begin(), l3.end());
    next_sample_index_ = first_sample_index + static_cast<std::int64_t>(l1.size());
    const std::size_t cycle_length =
        static_cast<std::size_t>(std::llround(sample_rate_hz_ / nominal_frequency_hz_));
    const std::size_t cycle_size = std::max<std::size_t>(cycle_length, 1);
    while (l1_.size() >= cycle_size) {
        const std::size_t refresh_size =
            std::min<std::size_t>(cycle_size, l1_.size());
        const std::int64_t refresh_index =
            first_sample_index +
            static_cast<std::int64_t>(l1_.size() - refresh_size);
        refresh(refresh_index);
        l1_.erase(l1_.begin(), l1_.begin() + refresh_stride_);
        l2_.erase(l2_.begin(), l2_.begin() + refresh_stride_);
        l3_.erase(l3_.begin(), l3_.begin() + refresh_stride_);
    }
}

void VoltageEventAnalyzer::refresh(std::int64_t refresh_index) {
    const std::size_t cycle_size =
        static_cast<std::size_t>(std::llround(sample_rate_hz_ / nominal_frequency_hz_));
    const std::size_t available = std::min(
        {cycle_size, l1_.size(), l2_.size(), l3_.size()});
    if (available == 0) {
        return;
    }
    const double r1 = pqa::dsp::true_rms(
        common::ConstDoubleSpan(l1_.data(), available));
    const double r2 = pqa::dsp::true_rms(
        common::ConstDoubleSpan(l2_.data(), available));
    const double r3 = pqa::dsp::true_rms(
        common::ConstDoubleSpan(l3_.data(), available));

    const double dip_limit = thresholds_.dip_fraction * u_din_;
    const double swell_limit = thresholds_.swell_fraction * u_din_;
    const double interruption_limit =
        thresholds_.interruption_fraction * u_din_;

    std::array<bool, 3> below_dip{
        r1 < dip_limit, r2 < dip_limit, r3 < dip_limit};
    const bool any_dip = below_dip[0] || below_dip[1] || below_dip[2];
    const bool interruption =
        r1 < interruption_limit &&
        r2 < interruption_limit &&
        r3 < interruption_limit;
    const bool swell =
        r1 > swell_limit || r2 > swell_limit || r3 > swell_limit;

    if (!open_event_.has_value()) {
        if (interruption) {
            open_event_ = OpenEvent{
                common::EventKind::Interruption,
                0x07,
                std::min({r1, r2, r3}),
                u_din_,
                refresh_index
            };
        } else if (any_dip) {
            std::uint8_t channels =
                (below_dip[0] ? 1U : 0U) |
                (below_dip[1] ? 2U : 0U) |
                (below_dip[2] ? 4U : 0U);
            open_event_ = OpenEvent{
                common::EventKind::Dip,
                channels,
                std::min({r1, r2, r3}),
                u_din_,
                refresh_index
            };
        } else if (swell) {
            open_event_ = OpenEvent{
                common::EventKind::Swell,
                0x07,
                std::max({r1, r2, r3}),
                u_din_,
                refresh_index
            };
        }
        return;
    }

    OpenEvent& event = *open_event_;
    if (event.kind == common::EventKind::Dip) {
        event.extreme = std::min(event.extreme, std::min({r1, r2, r3}));
        const double recovery = dip_limit *
            (1.0 + thresholds_.hysteresis_fraction);
        if (r1 >= recovery && r2 >= recovery && r3 >= recovery) {
            completed_events_.events.push_back(common::EventRecord{
                event.kind,
                event.affected_channels,
                event.extreme,
                event.reference,
                event.start,
                refresh_index,
                common::EventStatus::Closed,
                common::QualityFlags::None
            });
            open_event_.reset();
        }
    } else if (event.kind == common::EventKind::Interruption) {
        event.extreme = std::min(event.extreme, std::min({r1, r2, r3}));
        const double recovery = interruption_limit *
            (1.0 + thresholds_.hysteresis_fraction);
        if (r1 >= recovery || r2 >= recovery || r3 >= recovery) {
            completed_events_.events.push_back(common::EventRecord{
                event.kind,
                event.affected_channels,
                event.extreme,
                event.reference,
                event.start,
                refresh_index,
                common::EventStatus::Closed,
                common::QualityFlags::None
            });
            open_event_.reset();
        }
    } else {
        event.extreme = std::max(event.extreme, std::max({r1, r2, r3}));
        const double recovery = swell_limit *
            (1.0 - thresholds_.hysteresis_fraction);
        if (r1 <= recovery && r2 <= recovery && r3 <= recovery) {
            completed_events_.events.push_back(common::EventRecord{
                event.kind,
                event.affected_channels,
                event.extreme,
                event.reference,
                event.start,
                refresh_index,
                common::EventStatus::Closed,
                common::QualityFlags::None
            });
            open_event_.reset();
        }
    }
}

common::AnalysisBatch VoltageEventAnalyzer::take_events() {
    common::AnalysisBatch result = std::move(completed_events_);
    completed_events_ = common::AnalysisBatch{};
    return result;
}

common::AnalysisBatch VoltageEventAnalyzer::flush() {
    common::AnalysisBatch result = take_events();
    if (open_event_.has_value()) {
        const OpenEvent& event = *open_event_;
        result.events.push_back(common::EventRecord{
            event.kind,
            event.affected_channels,
            event.extreme,
            event.reference,
            event.start,
            std::nullopt,
            common::EventStatus::Incomplete,
            common::QualityFlags::Incomplete
        });
        open_event_.reset();
    }
    l1_.clear();
    l2_.clear();
    l3_.clear();
    return result;
}

}  // namespace pqa::analysis
