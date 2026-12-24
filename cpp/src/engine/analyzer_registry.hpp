#pragma once

#include "analysis/essential/harmonics.hpp"
#include "analysis/essential/unbalance.hpp"
#include "analysis/essential/voltage_events.hpp"
#include "analysis/essential/volts_amps_hertz.hpp"
#include "analysis/advanced/power_energy.hpp"
#include "analysis/advanced/transients.hpp"
#include "analysis/advanced/inrush.hpp"
#include "analysis/specialized/mains_signaling.hpp"
#include "analysis/advanced/flicker.hpp"

#include <variant>

namespace pqa::engine {

using AnalyzerVariant = std::variant<
    pqa::analysis::ElectricalMeasurement,
    pqa::analysis::HarmonicResult,
    pqa::analysis::SymmetricalComponents,
    pqa::analysis::PowerMeasurement,
    pqa::analysis::FlickerResult>;

}  // namespace pqa::engine
