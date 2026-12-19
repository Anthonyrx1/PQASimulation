add_executable(pqa_dsp_tests
    dsp_tests.cpp
)

target_link_libraries(pqa_dsp_tests PRIVATE pqa_dsp Catch2::Catch2WithMain)

if(MSVC)
    target_compile_options(pqa_dsp_tests PRIVATE /W4 /WX /fp:precise)
else()
    target_compile_options(pqa_dsp_tests PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()

add_test(NAME pqa_dsp_tests COMMAND pqa_dsp_tests)

add_executable(pqa_engine_tests
    engine_tests.cpp
)
target_link_libraries(pqa_engine_tests PRIVATE pqa_engine Catch2::Catch2WithMain)
if(MSVC)
    target_compile_options(pqa_engine_tests PRIVATE /W4 /WX /fp:precise)
else()
    target_compile_options(pqa_engine_tests PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()
add_test(NAME pqa_engine_tests COMMAND pqa_engine_tests)