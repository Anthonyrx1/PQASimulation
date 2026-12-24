// pybind11 is intentionally the only Python boundary in P1/P2 integration.
#include "engine/engine.hpp"

#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <array>
#include <cmath>
#include <stdexcept>

namespace py = pybind11;

namespace {

py::array_t<double> validate_array(
    py::dict payload,
    const char* key,
    std::optional<std::size_t> required_size = std::nullopt) {
    if (!payload.contains(py::str(key))) {
        throw py::value_error(std::string(key) + " is required");
    }
    py::object object = payload[py::str(key)];
    if (!py::isinstance<py::array>(object)) {
        throw py::type_error(std::string(key) + " must be a NumPy array");
    }
    py::array array = py::cast<py::array>(object);
    if (array.ndim() != 1) {
        throw py::value_error(std::string(key) + " must be one-dimensional");
    }
    if (!array.dtype().is(py::dtype::of<double>())) {
        throw py::type_error(std::string(key) + " must use float64");
    }
    py::array_t<double, py::array::c_style | py::array::forcecast> c_array =
        py::cast<py::array_t<double, py::array::c_style | py::array::forcecast>>(array);
    if (c_array.size() == 0) {
        throw py::value_error(std::string(key) + " must not be empty");
    }
    if (required_size.has_value() && c_array.size() != *required_size) {
        throw py::value_error("all sample channels must have matching lengths");
    }
    const py::buffer_info info = c_array.request();
    const double* data = static_cast<const double*>(info.ptr);
    for (py::ssize_t index = 0; index < info.size; ++index) {
        if (!std::isfinite(data[index])) {
            throw py::value_error(std::string(key) + " contains non-finite values");
        }
    }
    return c_array;
}

std::optional<double> config_double(py::dict config, const char* key, double fallback) {
    if (!config.contains(py::str(key))) {
        return fallback;
    }
    py::object value = config[py::str(key)];
    if (!py::isinstance<py::float_>(value) &&
        !py::isinstance<py::int_>(value)) {
        throw py::type_error(std::string(key) + " must be numeric");
    }
    return py::cast<double>(value);
}

std::size_t config_size(py::dict config, const char* key, std::size_t fallback) {
    if (!config.contains(py::str(key))) {
        return fallback;
    }
    py::object value = config[py::str(key)];
    if (!py::isinstance<py::int_>(value)) {
        throw py::type_error(std::string(key) + " must be an integer");
    }
    const py::ssize_t cast_value = py::cast<py::ssize_t>(value);
    if (cast_value <= 0) {
        throw py::value_error(std::string(key) + " must be positive");
    }
    return static_cast<std::size_t>(cast_value);
}

const char* analyzer_name(pqa::common::AnalyzerId analyzer) {
    switch (analyzer) {
        case pqa::common::AnalyzerId::Rms: return "RMS";
        case pqa::common::AnalyzerId::Harmonics: return "HARMONICS";
        case pqa::common::AnalyzerId::Unbalance: return "UNBALANCE";
        case pqa::common::AnalyzerId::VoltageEvents: return "VOLTAGE_EVENTS";
        case pqa::common::AnalyzerId::Frequency: return "FREQUENCY";
        case pqa::common::AnalyzerId::Flicker: return "FLICKER";
        case pqa::common::AnalyzerId::Transients: return "TRANSIENTS";
        case pqa::common::AnalyzerId::Inrush: return "INRUSH";
        case pqa::common::AnalyzerId::MainsSignaling: return "MAINS_SIGNALING";
        case pqa::common::AnalyzerId::PowerEnergy: return "POWER_ENERGY";
    }
    throw std::logic_error("unknown analyzer");
}

const char* quantity_name(pqa::common::QuantityId quantity) {
    switch (quantity) {
        case pqa::common::QuantityId::VoltageRms: return "VOLTAGE_RMS";
        case pqa::common::QuantityId::CurrentRms: return "CURRENT_RMS";
        case pqa::common::QuantityId::VoltagePeak: return "VOLTAGE_PEAK";
        case pqa::common::QuantityId::CurrentPeak: return "CURRENT_PEAK";
        case pqa::common::QuantityId::CrestFactor: return "CREST_FACTOR";
        case pqa::common::QuantityId::FundamentalFrequency: return "FUNDAMENTAL_FREQUENCY";
        case pqa::common::QuantityId::HarmonicMagnitude: return "HARMONIC_MAGNITUDE";
        case pqa::common::QuantityId::Thd: return "THD";
        case pqa::common::QuantityId::PositiveSequenceRatio: return "POSITIVE_SEQUENCE_RATIO";
        case pqa::common::QuantityId::NegativeSequenceRatio: return "NEGATIVE_SEQUENCE_RATIO";
        case pqa::common::QuantityId::ZeroSequenceRatio: return "ZERO_SEQUENCE_RATIO";
        case pqa::common::QuantityId::ActivePower: return "ACTIVE_POWER";
        case pqa::common::QuantityId::ReactivePower: return "REACTIVE_POWER";
        case pqa::common::QuantityId::ApparentPower: return "APPARENT_POWER";
        case pqa::common::QuantityId::PowerFactor: return "POWER_FACTOR";
        case pqa::common::QuantityId::DistortionPower: return "DISTORTION_POWER";
        case pqa::common::QuantityId::NeutralCurrentRms: return "NEUTRAL_CURRENT_RMS";
        case pqa::common::QuantityId::ActiveEnergy: return "ACTIVE_ENERGY";
        case pqa::common::QuantityId::ImportEnergy: return "IMPORT_ENERGY";
        case pqa::common::QuantityId::ExportEnergy: return "EXPORT_ENERGY";
        case pqa::common::QuantityId::ReactiveEnergy: return "REACTIVE_ENERGY";
        case pqa::common::QuantityId::FlickerPst: return "FLICKER_PST";
        case pqa::common::QuantityId::FlickerPlt: return "FLICKER_PLT";
        case pqa::common::QuantityId::MainsSignalingVoltage: return "MAINS_SIGNALING_VOLTAGE";
    }
    throw std::logic_error("unknown quantity");
}

const char* channel_name(pqa::common::ChannelId channel) {
    switch (channel) {
        case pqa::common::ChannelId::L1: return "L1";
        case pqa::common::ChannelId::L2: return "L2";
        case pqa::common::ChannelId::L3: return "L3";
        case pqa::common::ChannelId::Neutral: return "NEUTRAL";
    }
    throw std::logic_error("unknown channel");
}

py::dict batch_to_dict(const pqa::common::AnalysisBatch& batch) {
    py::list records;
    for (const pqa::common::Record& record : batch.records) {
        py::dict item;
        item["analyzer"] = analyzer_name(record.analyzer);
        item["quantity"] = quantity_name(record.quantity);
        item["channel"] = channel_name(record.channel);
        item["harmonic_order"] = record.harmonic_order.has_value()
            ? py::cast(*record.harmonic_order)
            : py::none();
        item["value"] = record.value;
        item["global_start_sample_index"] = record.global_start_sample_index;
        item["sample_count"] = record.sample_count;
        item["flags"] = static_cast<std::uint32_t>(record.flags);
        item["frequency_hz"] = record.frequency_hz.has_value()
            ? py::cast(*record.frequency_hz)
            : py::none();
        records.append(item);
    }

    py::list events;
    for (const pqa::common::EventRecord& event : batch.events) {
        py::dict item;
        item["kind"] = event.kind == pqa::common::EventKind::Dip
            ? "DIP"
            : event.kind == pqa::common::EventKind::Swell
                ? "SWELL"
                : event.kind == pqa::common::EventKind::Interruption
                    ? "INTERRUPTION"
                    : event.kind == pqa::common::EventKind::Transient
                        ? "TRANSIENT"
                        : "INRUSH";
        py::list channels;
        if ((event.affected_channels & 1U) != 0) channels.append("L1");
        if ((event.affected_channels & 2U) != 0) channels.append("L2");
        if ((event.affected_channels & 4U) != 0) channels.append("L3");
        item["affected_channels"] = channels;
        item["extreme_value"] = event.extreme_value;
        item["reference_value"] = event.reference_value;
        item["start_sample_index"] = event.start_sample_index;
        item["end_sample_index"] = event.end_sample_index.has_value()
            ? py::cast(*event.end_sample_index)
            : py::none();
        item["status"] = event.status == pqa::common::EventStatus::Open
            ? "OPEN"
            : event.status == pqa::common::EventStatus::Closed
                ? "CLOSED"
                : "INCOMPLETE";
        item["flags"] = static_cast<std::uint32_t>(event.flags);
        events.append(item);
    }

    py::dict result;
    result["records"] = records;
    result["events"] = events;
    result["dropped_records"] = batch.dropped_records;
    result["flags"] = static_cast<std::uint32_t>(batch.flags);
    py::list captures;
    for (const pqa::common::CaptureRecord& capture : batch.captures) {
        py::dict item;
        item["analyzer"] = analyzer_name(capture.analyzer);
        item["kind"] = capture.kind == pqa::common::EventKind::Transient
            ? "TRANSIENT"
            : "INRUSH";
        item["channel"] = channel_name(capture.channel);
        item["start_sample_index"] = capture.start_sample_index;
        item["trigger_sample_index"] = capture.trigger_sample_index;
        item["sample_rate"] = capture.sample_rate;
        py::list samples;
        for (double sample : capture.samples) {
            samples.append(sample);
        }
        item["samples"] = samples;
        captures.append(item);
    }
    result["captures"] = captures;
    return result;
}

class NativeEngineWrapper {
public:
    explicit NativeEngineWrapper(pqa::common::EngineConfig config)
        : engine_(config) {}

    py::dict process_block(py::dict payload) {
        py::array_t<double, py::array::c_style> l1 =
            validate_array(payload, "voltage_l1");
        py::array_t<double, py::array::c_style> l2 =
            validate_array(payload, "voltage_l2", l1.size());
        py::array_t<double, py::array::c_style> l3 =
            validate_array(payload, "voltage_l3", l1.size());
        py::array_t<double, py::array::c_style> i1 =
            validate_array(payload, "current_l1", l1.size());
        py::array_t<double, py::array::c_style> i2 =
            validate_array(payload, "current_l2", l1.size());
        py::array_t<double, py::array::c_style> i3 =
            validate_array(payload, "current_l3", l1.size());

        if (!payload.contains(py::str("sample_rate")) ||
            !payload.contains(py::str("first_sample_index"))) {
            throw py::value_error("sample_rate and first_sample_index are required");
        }
        const double sample_rate = py::cast<double>(payload["sample_rate"]);
        const py::ssize_t first_index =
            py::cast<py::ssize_t>(payload["first_sample_index"]);
        if (first_index < 0) {
            throw py::value_error("first_sample_index must be non-negative");
        }

        pqa::engine::EngineInputBlock input{
            pqa::common::ConstDoubleSpan(
                l1.data(), static_cast<std::size_t>(l1.size())),
            pqa::common::ConstDoubleSpan(
                l2.data(), static_cast<std::size_t>(l2.size())),
            pqa::common::ConstDoubleSpan(
                l3.data(), static_cast<std::size_t>(l3.size())),
            pqa::common::ConstDoubleSpan(
                i1.data(), static_cast<std::size_t>(i1.size())),
            pqa::common::ConstDoubleSpan(
                i2.data(), static_cast<std::size_t>(i2.size())),
            pqa::common::ConstDoubleSpan(
                i3.data(), static_cast<std::size_t>(i3.size())),
            std::nullopt,
            sample_rate,
            static_cast<std::int64_t>(first_index)
        };
        return batch_to_dict(engine_.process_block(input));
    }

    py::dict flush() {
        return batch_to_dict(engine_.flush());
    }

    void reset() {
        engine_.reset();
    }

private:
    pqa::engine::Engine engine_;
};

}  // namespace

PYBIND11_MODULE(_native, module) {
    module.doc() = "Native PQA compute engine";

    py::class_<NativeEngineWrapper>(module, "NativeEngine")
        .def("process_block", &NativeEngineWrapper::process_block)
        .def("flush", &NativeEngineWrapper::flush)
        .def("reset", &NativeEngineWrapper::reset);

    module.def("create_engine", [](py::dict config) {
        pqa::common::EngineConfig native_config;
        native_config.nominal_frequency_hz =
            *config_double(config, "nominal_frequency_hz", 60.0);
        native_config.u_din_vrms_ln =
            *config_double(config, "u_din", 120.0);
        native_config.nominal_current_arms =
            *config_double(config, "nominal_current", 10.0);
        native_config.sample_rate_hz =
            *config_double(config, "sample_rate", 60000.0);
        native_config.block_size =
            config_size(config, "block_size", 512);
        native_config.h_max =
            config_size(config, "h_max", 50);
        native_config.output_capacity =
            config_size(config, "output_capacity", 1000);
        native_config.tracking_minimum_amplitude =
            *config_double(config, "tracking_minimum_amplitude", 12.0);
        if (config.contains(py::str("thresholds"))) {
            py::dict thresholds = py::cast<py::dict>(config["thresholds"]);
            native_config.thresholds.dip_fraction =
                *config_double(thresholds, "dip_fraction", 0.90);
            native_config.thresholds.swell_fraction =
                *config_double(thresholds, "swell_fraction", 1.10);
            native_config.thresholds.interruption_fraction =
                *config_double(thresholds, "interruption_fraction", 0.10);
            native_config.thresholds.hysteresis_fraction =
                *config_double(thresholds, "hysteresis_fraction", 0.02);
            native_config.thresholds.transient_fraction =
                *config_double(thresholds, "transient_fraction", 0.20);
            native_config.thresholds.inrush_multiplier =
                *config_double(thresholds, "inrush_multiplier", 2.0);
        }
        if (config.contains(py::str("flicker"))) {
            py::dict flicker = py::cast<py::dict>(config["flicker"]);
            native_config.flicker.pst_interval_seconds =
                *config_double(flicker, "pst_interval_seconds", 600.0);
            native_config.flicker.plt_window_seconds =
                *config_double(flicker, "plt_window_seconds", 7200.0);
            native_config.flicker.nominal_voltage_v =
                *config_double(flicker, "nominal_voltage_v", 120.0);
            native_config.flicker.nominal_frequency_hz =
                *config_double(flicker, "nominal_frequency_hz", 60.0);
            if (native_config.flicker.pst_interval_seconds <= 0.0 ||
                native_config.flicker.plt_window_seconds <= 0.0) {
                throw py::value_error("flicker intervals must be positive");
            }
        }
        if (config.contains(py::str("enabled_analyzers"))) {
            py::sequence enabled = py::cast<py::sequence>(
                config["enabled_analyzers"]);
            native_config.enabled_analyzers.reserve(enabled.size());
            for (py::handle analyzer : enabled) {
                native_config.enabled_analyzers.push_back(
                    py::cast<std::string>(analyzer));
            }
        }
        if (config.contains(py::str("signaling_frequencies_hz"))) {
            py::sequence frequencies = py::cast<py::sequence>(
                config["signaling_frequencies_hz"]);
            native_config.mains_signaling.signaling_frequencies_hz.clear();
            native_config.mains_signaling.signaling_frequencies_hz.reserve(
                frequencies.size());
            for (py::handle frequency : frequencies) {
                native_config.mains_signaling.signaling_frequencies_hz.push_back(
                    py::cast<double>(frequency));
            }
        }
        return std::make_unique<NativeEngineWrapper>(native_config);
    });
}