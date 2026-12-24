cmake_minimum_required(VERSION 3.24)

include(FetchContent)

# Use CMake's modern FindPython API so pybind11 does not fall back to
# FindPythonLibsNew and a potentially unrelated Python on PATH.
set(PYBIND11_FINDPYTHON ON)
find_package(Python COMPONENTS Interpreter Development.Module REQUIRED)

FetchContent_Declare(
    Catch2
    GIT_REPOSITORY https://github.com/catchorg/Catch2.git
    GIT_TAG v3.7.1
)
FetchContent_MakeAvailable(Catch2)

FetchContent_Declare(
    pybind11
    GIT_REPOSITORY https://github.com/pybind/pybind11.git
    GIT_TAG v2.13.6
)
FetchContent_MakeAvailable(pybind11)

FetchContent_Declare(
    pocketfft
    GIT_REPOSITORY https://github.com/mreineck/pocketfft.git
    GIT_TAG 2b80f5e8f323e5c5f5aa8f4f579265d9c364728d
)
FetchContent_MakeAvailable(pocketfft)

add_library(pqa_common INTERFACE)
target_compile_features(pqa_common INTERFACE cxx_std_20)
target_include_directories(pqa_common INTERFACE
    ${CMAKE_CURRENT_SOURCE_DIR}/src
)

add_library(pqa_dsp
    src/dsp/conditioning.cpp
    src/dsp/rms.cpp
    src/dsp/frequency.cpp
    src/dsp/window.cpp
    src/dsp/fft.cpp
    src/dsp/resampler.cpp
    src/dsp/aggregation.cpp
    src/dsp/cycle_framer.cpp
)
target_include_directories(pqa_dsp PUBLIC src)
target_include_directories(pqa_dsp PUBLIC ${pocketfft_SOURCE_DIR})
target_link_libraries(pqa_dsp PUBLIC pqa_common)

add_library(pqa_analysis
    src/analysis/essential/volts_amps_hertz.cpp
    src/analysis/essential/harmonics.cpp
    src/analysis/essential/unbalance.cpp
    src/analysis/essential/voltage_events.cpp
    src/analysis/advanced/power_energy.cpp
    src/analysis/advanced/flicker.cpp
    src/analysis/advanced/transients.cpp
    src/analysis/advanced/inrush.cpp
    src/analysis/specialized/mains_signaling.cpp
    src/analysis/advanced/flicker.cpp
)
target_include_directories(pqa_analysis PUBLIC src)
target_link_libraries(pqa_analysis PUBLIC pqa_common pqa_dsp)

add_library(pqa_engine
    src/engine/analyzer_registry.cpp
    src/engine/engine.cpp
)
target_include_directories(pqa_engine PUBLIC src)
target_link_libraries(pqa_engine PUBLIC pqa_common pqa_analysis pqa_dsp)

if(MSVC)
    target_compile_options(pqa_dsp PRIVATE /W4 /WX /wd4324 /wd4127 /fp:precise)
else()
    target_compile_options(pqa_dsp PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()
foreach(target pqa_analysis pqa_engine)
    if(MSVC)
        target_compile_options(${target} PRIVATE /W4 /WX /fp:precise)
    else()
        target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Werror)
    endif()
endforeach()

pybind11_add_module(_native bindings/module.cpp)
target_link_libraries(_native PRIVATE pqa_engine pqa_analysis pqa_dsp)
if(MSVC)
    target_compile_options(_native PRIVATE /W4 /WX /wd4389 /wd4244 /fp:precise)
else()
    target_compile_options(_native PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()

install(TARGETS _native LIBRARY DESTINATION pqa)
if(MINGW)
    get_filename_component(_mingw_bin_dir "${CMAKE_CXX_COMPILER}" DIRECTORY)
    foreach(_runtime libgcc_s_seh-1.dll libstdc++-6.dll libwinpthread-1.dll)
        set(_runtime_path "${_mingw_bin_dir}/${_runtime}")
        if(EXISTS "${_runtime_path}")
            install(FILES "${_runtime_path}" DESTINATION pqa)
        endif()
    endforeach()
endif()

enable_testing()
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../tests/cpp tests/cpp)