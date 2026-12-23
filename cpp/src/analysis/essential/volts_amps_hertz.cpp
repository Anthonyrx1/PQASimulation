#include "analysis/essential/volts_amps_hertz.hpp"

#include "dsp/frequency.hpp"
#include "dsp/rms.hpp"

#include <array>
#include <utility>

namespace pqa::analysis {

ElectricalMeasurement analyze_v_i_hz(
    common::ConstDoubleSpan voltage_l1,
    common::ConstDoubleSpan voltage_l2,
    common::ConstDoubleSpan voltage_l3,
    common::ConstDoubleSpan current_l1,
    common::ConstDoubleSpan current_l2,
    common::ConstDoubleSpan current_l3,
    double sample_rate_hz,
    double nominal_frequency_hz,
    double tracking_minimum_amplitude,
    std::int64_t) {
    const pqa::dsp::RmsResult v1 = pqa::dsp::analyze_rms(voltage_l1);
    const pqa::dsp::RmsResult v2 = pqa::dsp::analyze_rms(voltage_l2);
    const pqa::dsp::RmsResult v3 = pqa::dsp::analyze_rms(voltage_l3);
    const pqa::dsp::RmsResult i1 = pqa::dsp::analyze_rms(current_l1);
    const pqa::dsp::RmsResult i2 = pqa::dsp::analyze_rms(current_l2);
    const pqa::dsp::RmsResult i3 = pqa::dsp::analyze_rms(current_l3);
    const pqa::dsp::FrequencyEstimate frequency =
        pqa::dsp::estimate_frequency(
            voltage_l1,
            sample_rate_hz,
            nominal_frequency_hz,
            tracking_minimum_amplitude);
    return {
        v1.rms, v2.rms, v3.rms,
        i1.rms, i2.rms, i3.rms,
        frequency.locked ? frequency.frequency_hz : nominal_frequency_hz,
        frequency.locked
    };
}

common::AnalysisBatch volts_amps_hertz_batch(
    common::ConstDoubleSpan voltage_l1,
    common::ConstDoubleSpan voltage_l2,
    common::ConstDoubleSpan voltage_l3,
    common::ConstDoubleSpan current_l1,
    common::ConstDoubleSpan current_l2,
    common::ConstDoubleSpan current_l3,
    double sample_rate_hz,
    double nominal_frequency_hz,
    double tracking_minimum_amplitude,
    std::int64_t start_sample_index) {
    const ElectricalMeasurement measurement = analyze_v_i_hz(
        voltage_l1, voltage_l2, voltage_l3,
        current_l1, current_l2, current_l3,
        sample_rate_hz, nominal_frequency_hz,
        tracking_minimum_amplitude, start_sample_index);
    common::AnalysisBatch batch;
    const std::array<std::pair<common::ChannelId, double>, 6> values{{
        {common::ChannelId::L1, measurement.voltage_l1_rms},
        {common::ChannelId::L2, measurement.voltage_l2_rms},
        {common::ChannelId::L3, measurement.voltage_l3_rms},
        {common::ChannelId::L1, measurement.current_l1_rms},
        {common::ChannelId::L2, measurement.current_l2_rms},
        {common::ChannelId::L3, measurement.current_l3_rms}
    }};
    for (std::size_t index = 0; index < values.size(); ++index) {
        batch.records.push_back(common::Record{
            common::AnalyzerId::Rms,
            index < 3 ? common::QuantityId::VoltageRms
                      : common::QuantityId::CurrentRms,
            values[index].first,
            std::nullopt,
            values[index].second,
            start_sample_index,
            voltage_l1.size(),
            common::QualityFlags::None
        });
    }
    // Frequency is derived from L1 voltage only. The result is intentionally
    // reported on ChannelId::L1 rather than as a three-phase composite.
    batch.records.push_back(common::Record{
        common::AnalyzerId::Frequency,
        common::QuantityId::FundamentalFrequency,
        common::ChannelId::L1,
        std::nullopt,
        measurement.frequency_hz,
        start_sample_index,
        voltage_l1.size(),
        measurement.frequency_locked
            ? common::QualityFlags::None
            : common::QualityFlags::TrackingLost
    });
    return batch;
}

}  // namespace pqa::analysis
