#pragma once

#include "common/outputs.hpp"

#include <concepts>
#include <variant>

namespace pqa::analysis {

template <typename T>
concept AnalyzerConcept = requires(T& analyzer, common::AnalysisBatch& batch) {
    { analyzer.reset() } -> std::same_as<void>;
    { analyzer.process(batch) } -> std::same_as<void>;
    { analyzer.flush(batch) } -> std::same_as<void>;
};

}  // namespace pqa::analysis
