#include "analysis/advanced/power_energy.hpp"

#include "dsp/aggregation.hpp"
#include "dsp/rms.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace pqa::analysis {

PowerMeasurement analyze_power(
    common::ConstDoubleSpan voltage,
    common::ConstDoubleSpan current,
    double sample_rate_hz,
    double nominal_frequency_hz) {
    (void)sample_rate_hz;
    (void)nominal_frequency_hz;
    if (voltage.size() != current.size()) {
        throw std::invalid_argument("voltage and current lengths must match");
    }
    if (voltage.empty()) {
        throw std::invalid_argument("power input must not be empty");
    }
    pqa::dsp::CompensatedSum product;
    for (std::size_t index = 0; index < voltage.size(); ++index) {
        product.add(voltage[index] * current[index]);
    }
    const double active =
        product.value() / static_cast<double>(voltage.size());
    const double v_rms = pqa::dsp::true_rms(voltage);
    const double i_rms = pqa::dsp::true_rms(current);
    const double apparent = v_rms * i_rms;
    const double power_factor =
        apparent > 1e-12 ? active / apparent : 0.0;
    const double reactive =
        0.0;
    const double distortion_squared =
        apparent * apparent - active * active - reactive * reactive;
    const double distortion = std::sqrt(std::max(0.0, distortion_squared));
    return PowerMeasurement{
        active,
        reactive,
        apparent,
        power_factor,
        distortion
    };
}

common::AnalysisBatch power_energy_batch(
    common::ConstDoubleSpan voltage_l1,
    common::ConstDoubleSpan voltage_l2,
    common::ConstDoubleSpan voltage_l3,
    common::ConstDoubleSpan current_l1,
    common::ConstDoubleSpan current_l2,
    common::ConstDoubleSpan current_l3,
    double sample_rate_hz,
    double nominal_frequency_hz,
    std::int64_t start_sample_index) {
    const PowerMeasurement l1 = analyze_power(
        voltage_l1, current_l1, sample_rate_hz, nominal_frequency_hz);
    const PowerMeasurement l2 = analyze_power(
        voltage_l2, current_l2, sample_rate_hz, nominal_frequency_hz);
    const PowerMeasurement l3 = analyze_power(
        voltage_l3, current_l3, sample_rate_hz, nominal_frequency_hz);

    common::AnalysisBatch batch;
    const double active = l1.active_watts + l2.active_watts + l3.active_watts;
    const double apparent = l1.apparent_va + l2.apparent_va + l3.apparent_va;
    const double reactive = l1.reactive_var + l2.reactive_var + l3.reactive_var;
    const double distortion = std::sqrt(std::max(
        0.0,
        apparent * apparent - active * active - reactive * reactive));

    batch.records.push_back(common::Record{
        common::AnalyzerId::PowerEnergy,
        common::QuantityId::ActivePower,
        common::ChannelId::L1,
        std::nullopt,
        active,
        start_sample_index,
        voltage_l1.size(),
        common::QualityFlags::None
    });
    batch.records.push_back(common::Record{
        common::AnalyzerId::PowerEnergy,
        common::QuantityId::ApparentPower,
        common::ChannelId::L1,
        std::nullopt,
        apparent,
        start_sample_index,
        voltage_l1.size(),
        common::QualityFlags::None
    });
    batch.records.push_back(common::Record{
        common::AnalyzerId::PowerEnergy,
        common::QuantityId::DistortionPower,
        common::ChannelId::L1,
        std::nullopt,
        distortion,
        start_sample_index,
        voltage_l1.size(),
        common::QualityFlags::None
    });
    return batch;
}

}  // namespace pqa::analysis
