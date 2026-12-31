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

## Package and stage a candidate

Run `scripts/package_native.py` with the target name, built executable, CMake
dependency directory and output directory. It emits a ZIP and a catalog
fragment containing the exact digests. The GitHub workflow builds the
platform packages as CI artifacts. Stage the identical ZIP files at the
versioned catalog URLs before attempting an end-to-end network install.

Run `python3 scripts/build_addon.py --candidate --catalog FRAGMENT.json` with
one catalog fragment per target. The default build embeds the checked-in, verified
catalog. Candidate builds need at least one real fragment. See
[native worker protocol](native-worker-protocol.md) for process communication.

## Local verification

On Debian 13 x86_64 the worker built successfully. The model-loading self-test
passed with multilingual Base Q5 and Silero 6.2.0 after SHA-256 verification.
One JSONL process reported ready for Italian and then Russian, with zero
milliseconds reported on the second configuration. This checks model reuse.
The platform matrix, physical microphone, and recognition benchmark still
require verification.


On Anki 26.09.4, `scripts/verify_native_candidate.py` installed the candidate
through Anki's add-on manager in a temporary directory, provisioned the actual
ZIP and verified model files using an injected file transport, and started a
fresh QProcess that reported `model_ready`. The candidate's HTTPS release URLs,
physical microphone recording and the model quality comparison remain release
gates.

## Optional Linux x86-64 AVX2 variant

The portable profile remains the default. To build for a compatible x86-64
machine, configure a separate build directory with `-DSPEECH_WORKER_AVX2=ON`.
Package that binary with `scripts/package_native.py --avx2`. The catalog
requires AVX, AVX2, FMA, F16C and BMI2 in addition to SSE4.2. The Linux installer
checks those features on every visible processor before activation or launch.
Keep the portable artifact for machines that lack any of those features.

On the Debian 13 development machine (Ryzen 7 PRO 4750U), a three-second clip
from the upstream JFK sample took a median of 7.26 s with the portable build
and 1.15 s with AVX2, after the first inference. Both used the same multilingual
Base Q5 model and decoded the same words with different punctuation. These
measurements exclude recording, silence detection and Anki rendering.

The CI candidate job assembles the four portable desktop targets plus Linux
AVX2 into one add-on archive. The installer prefers AVX2 when all required CPU
features are present and otherwise provisions the portable build. An already
installed and verified portable worker can still be used on an AVX2 machine.
The release archive URLs in the catalog must serve the exact ZIPs from that
same CI run before testing the network setup.

## Public download verification for the second candidate

All five GitHub pre-release asset sizes and SHA-256 digests matched the first
CI candidate catalog. The online installation test then observed that both
pinned Hugging Face model URLs redirected to `us.aws.cdn.hf.co`. Candidate
0.2.0-rc.2 accepts this exact HTTPS host and uses the original five worker
catalog fragments. On Debian 13, Anki 26.09.4 installed the second candidate
in temporary storage, downloaded and verified the GitHub worker and both
models from their public URLs, preserved the runtime across reinstallation,
and initialized the Italian model in a new Qt worker. To repeat the
public-download test, run `scripts/verify_native_candidate.py ADDON` with
Anki's bundled Python and without a local asset directory.
