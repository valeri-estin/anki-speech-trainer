cmake_minimum_required(VERSION 3.24)
project(speech_worker VERSION 0.2.0 LANGUAGES C CXX)
include(FetchContent)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
foreach(option WHISPER_BUILD_TESTS WHISPER_BUILD_EXAMPLES WHISPER_BUILD_SERVER
               WHISPER_COREML GGML_METAL GGML_NATIVE GGML_AVX GGML_AVX2 GGML_AVX_VNNI
               GGML_FMA GGML_F16C GGML_BMI2 GGML_OPENMP GGML_ACCELERATE)
  set(${option} OFF CACHE BOOL "" FORCE)
endforeach()
option(SPEECH_WORKER_AVX2 "Require AVX2, FMA, F16C and BMI2 on x86-64" OFF)
if(SPEECH_WORKER_AVX2)
  if(NOT CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64|amd64)$")
    message(FATAL_ERROR "SPEECH_WORKER_AVX2 requires an x86-64 target")
  endif()
  foreach(feature GGML_AVX GGML_AVX2 GGML_FMA GGML_F16C GGML_BMI2)
    set(${feature} ON CACHE BOOL "" FORCE)
  endforeach()
endif()
FetchContent_Declare(whisper
  URL https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/7d75b14994ae7f59623e2471445e2355fe506ed2
  URL_HASH SHA256=cae9f2dd6dddc2d1a966ee3d0774c121f2ed325fb87238513ce1bf8e861ae4e4)
FetchContent_Declare(miniaudio
  URL https://codeload.github.com/mackron/miniaudio/tar.gz/f40cf03f80cdb7e741d43e53b7e706e8c1394bcf
  URL_HASH SHA256=412326cf55133404cbfb81ec8974b10149dc68732ce5bdeee8ba9cfc2695d646
  SOURCE_SUBDIR unused)
FetchContent_Declare(json
  URL https://codeload.github.com/nlohmann/json/tar.gz/65ee68451d8eb2b5f3a30b410476ab83deb3289b
  URL_HASH SHA256=13ef31d691947940a08909f8e0772f1d7d68e5da1678ee812a49c4bb0c996b2f)
FetchContent_MakeAvailable(whisper miniaudio json)
find_package(Threads REQUIRED)
add_executable(speech-worker worker.cpp)
target_compile_features(speech-worker PRIVATE cxx_std_17)
target_include_directories(speech-worker PRIVATE ${miniaudio_SOURCE_DIR})
target_link_libraries(speech-worker PRIVATE whisper nlohmann_json::nlohmann_json Threads::Threads ${CMAKE_DL_LIBS})
enable_testing()
add_test(NAME worker_identity COMMAND speech-worker --self-test)
set_tests_properties(worker_identity PROPERTIES PASS_REGULAR_EXPRESSION "speech-worker")
find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_test(NAME worker_protocol
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_protocol.py $<TARGET_FILE:speech-worker>)
set_tests_properties(worker_identity worker_protocol PROPERTIES TIMEOUT 10)
