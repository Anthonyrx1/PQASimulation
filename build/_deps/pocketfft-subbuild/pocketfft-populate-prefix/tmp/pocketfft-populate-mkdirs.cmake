# Distributed under the OSI-approved BSD 3-Clause License.  See accompanying
# file LICENSE.rst or https://cmake.org/licensing for details.

cmake_minimum_required(VERSION ${CMAKE_VERSION}) # this file comes with cmake

# If CMAKE_DISABLE_SOURCE_CHANGES is set to true and the source directory is an
# existing directory in our source tree, calling file(MAKE_DIRECTORY) on it
# would cause a fatal error, even though it would be a no-op.
if(NOT EXISTS "C:/Users/antho/PersonalProjects/PQASimulation/build/_deps/pocketfft-src")
  file(MAKE_DIRECTORY "C:/Users/antho/PersonalProjects/PQASimulation/build/_deps/pocketfft-src")
endif()
file(MAKE_DIRECTORY
  "C:/Users/antho/PersonalProjects/PQASimulation/build/_deps/pocketfft-build"
  "C:/Users/antho/PersonalProjects/PQASimulation/build/_deps/pocketfft-subbuild/pocketfft-populate-prefix"
  "C:/Users/antho/PersonalProjects/PQASimulation/build/_deps/pocketfft-subbuild/pocketfft-populate-prefix/tmp"
  "C:/Users/antho/PersonalProjects/PQASimulation/build/_deps/pocketfft-subbuild/pocketfft-populate-prefix/src/pocketfft-populate-stamp"
  "C:/Users/antho/PersonalProjects/PQASimulation/build/_deps/pocketfft-subbuild/pocketfft-populate-prefix/src"
  "C:/Users/antho/PersonalProjects/PQASimulation/build/_deps/pocketfft-subbuild/pocketfft-populate-prefix/src/pocketfft-populate-stamp"
)

set(configSubDirs Debug)
foreach(subDir IN LISTS configSubDirs)
    file(MAKE_DIRECTORY "C:/Users/antho/PersonalProjects/PQASimulation/build/_deps/pocketfft-subbuild/pocketfft-populate-prefix/src/pocketfft-populate-stamp/${subDir}")
endforeach()
if(cfgdir)
  file(MAKE_DIRECTORY "C:/Users/antho/PersonalProjects/PQASimulation/build/_deps/pocketfft-subbuild/pocketfft-populate-prefix/src/pocketfft-populate-stamp${cfgdir}") # cfgdir has leading slash
endif()
