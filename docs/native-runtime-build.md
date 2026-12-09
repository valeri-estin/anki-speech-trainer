# Native worker development

The development worker is built from pinned source archives using CMake 3.24
or newer and a C++17 compiler. The CMake file records each commit and archive
SHA-256. CPU inference is selected and the x86 build uses SSE4.2 without AVX.

```sh
cmake -S native-worker -B build/native -DCMAKE_BUILD_TYPE=Release
cmake --build build/native --config Release
ctest --test-dir build/native -C Release --output-on-failure
```

The standalone worker supports `--self-test` for identity and
`--self-test MODEL VAD_MODEL` for model loading without microphone access.
`--run MODEL VAD_MODEL` uses stdin and stdout for JSONL v2. The worker trusts the
caller to select verified model files.

The Anki reviewer still uses the Python worker. Release work includes the
trusted artifact catalog, graphical provisioning, switching the controller to
JSONL v2, microphone and performance tests, and packaged installation on each
supported operating system.

## Local verification

On Debian 13 x86_64 the worker built successfully. The model-loading self-test
passed with multilingual Base Q5 and Silero 6.2.0 after SHA-256 verification.
One JSONL process reported ready for Italian and then Russian, with zero
milliseconds reported on the second configuration. This checks model reuse.
The platform matrix, physical microphone, and recognition benchmark still
require verification.
