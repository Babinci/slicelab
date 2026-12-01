# Third-party notices

SliceLab uses Audio Plugin Coder by Noizefield as a pinned source submodule. APC is MIT licensed. Its license is `vendor/audio-plugin-coder/LICENSE.md`.

JUCE 9.0.1 is the framework's pinned nested dependency. This open-source project uses JUCE under its AGPLv3 option. JUCE's exact license and notices are in `vendor/audio-plugin-coder/_tools/JUCE/LICENSE.md`.

Rubber Band Library 3.3.0 is pinned in `vendor/rubberband` and built into the plugin. Its free-software license is GPL version 2 or later; this AGPLv3 project uses its GPLv3 option. `cmake/RubberBand.cmake` applies a bounded reset-buffer reuse change to a build-directory copy of `BinClassifier.h`. The pinned upstream source is unchanged. The exact terms are in `vendor/rubberband/COPYING`. FFTW3 and libsamplerate remain host runtime dependencies. See [Rubber Band Library](https://breakfastquay.com/rubberband/).

The optional remote stem worker uses ZFTurbo's four-source BS-RoFormer checkpoint `model_bs_roformer_ep_17_sdr_9.6568.ckpt`. Credit for the checkpoint goes to ZFTurbo. Its [specific MIT grant and training-data qualification](https://github.com/ZFTurbo/Music-Source-Separation-Training/issues/254) are separate from the inference software's license. Weights are downloaded to a private cache and are not included in this source repository or VST3 bundle. The pinned model and configuration hashes are recorded by the worker.

The optional background key refinement calls a separately installed analyzer built on S-KEY, the key-estimation model from Deezer Research (ICASSP 2025, https://arxiv.org/abs/2501.12907), and the Essentia library from the Music Technology Group, Universitat Pompeu Fabra (AGPL-3.0). Neither is included in this repository or the VST3 bundle; each keeps its own licence. The plug-in shows "S-KEY" only to name the analyzer that produced a result.

SliceLab is an independent implementation. It is not affiliated with or endorsed by Serato or any other sampler vendor, and it contains no third-party sampler's code, models, branding, or artwork. Product names are trademarks of their owners.
