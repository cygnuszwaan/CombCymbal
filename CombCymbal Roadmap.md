# CombCymbal roadmap

Prepared 12 December 2026, starting from the v6b Plugdata patch and the parallel-comb cymbal tutorial.

## Where we are

* **v6b (Plugdata):** takes audio in, with the transient supplied by a separate synth. A stereo wash loop (self phase distortion, allpasses, vibrato) feeds 12 feedback combs in three banks, each with a frequency shifter. Four cymbal types with 8 user slots each.
* **Stereo:** width comes only from the `spread` slider, and 0 is true mono (the right loop is pulled toward the left, so old differences are flushed).
* **Known limits:** loop and comb delays can't go below one 64-sample block in vanilla Pd. The sliders aren't mapped to DAW automation. Tunings are chosen by ear. The only nonlinearity sits upstream of the combs.

## Why a compiled plug-in is the right destination

The tutor was limited by DAW buffer size and plugin latency, and vanilla Pd has the same limit: a feedback loop cannot be shorter than one block unless it lives in a `[block~ 1]` subpatch, which costs a lot of CPU. A compiled CLAP/VST3 processes feedback sample by sample, so:

* Loop and comb delays can be as short as a few samples, which gives the pitch range the tutorial's model assumes.
* Heavier ideas (mixed feedback network, resonator nonlinearity, long allpass cascades) become affordable.
* Proper host automation, state saving and zero reported latency come with the format.

Plugdata stays useful for fast experiments, but the roadmap treats it as the prototype and the compiled plug-in as the product.

## Phase 0: Quick wins in the patch (small)

These work within the 64-sample limit, because every comb frequency is already below about 690 Hz.

1. **Per-bank decay tilt.** A `tilt` control makes banks 2 and 3 decay faster than bank 1, since highs die sooner than mids in a real cymbal.
2. **Tuning generator.** A button that creates a comb set from constant average spacing plus jitter, with optional lock on individual combs. Plates have roughly even modal density, so this gives structure to the by-ear approach.
3. **Coupling slider.** Morphs the 12 combs from independent (today) to a feedback delay network with a lossless mixing matrix, with damping applied per line. Needs listening tests: mixing may blur the distinct tuning, so the slider's top end may be rarely used.
4. **Flush the comb tails to mono at spread 0.** Optional, since the tails fade on their own within a few seconds.

## Phase 1: Measurement harness (small, do early)

The tutor could not tell skill problems from model problems. A repeatable set of measurements settles that, and it lets every later change be judged against numbers.

* **Metrics:** decay time per frequency band, brightness (spectral centroid) over time, the swell curve over repeated hits, peak level, and stereo correlation (side-to-mid level after a re-hit).
* **Rig:** headless Pd renders, as already used for testing, scripted in Python. For the compiled plug-in, the same metrics run on offline renders of the DSP core.
* **Reference fitting (needs your reference cymbal recordings, ideally ones you own or are licensed):** an automatic search over comb tunings, decay, tilt, shift and loop settings to match a reference's long-term spectrum and decay curve. Treat the result as a starting preset to refine by ear, not a finished sound.
* **Regression tests:** spread 0 stays mono after a re-hit; no NaN or runaway level after thousands of random hits; preset round-trip; behaviour at 44.1, 48, 96 and 192 kHz.

## Phase 2: Model research (medium)

Prototype in Plugdata where it fits within the block limit, otherwise in the C++ core (Phase 3). Judge each idea with the Phase 1 metrics and by ear, and keep only what helps.

* **Nonlinearity inside the resonators.** A small amplitude-dependent delay wobble inside each comb bank, so the ringing tail keeps evolving and reacts to later hits. Watch for instability: it needs a hard limiter and a gain ceiling.
* **Dispersion cascade.** Replace or augment the two allpasses plus vibrato with a long allpass cascade, so high frequencies arrive before lows, as in a real plate. The unknown is CPU cost against audible gain, since the loop runs twice (once per channel).
* **Feedback delay network refinements.** If the coupling slider proves useful, test different matrix types and per-line damping.
* **Stereo design.** Decide whether width stays an emergent property of two loops (as now) or becomes an explicit control, and keep the mono guarantee either way.
* **Waveguide (bidirectional delay) experiments.** The tutor's own suggestion; research only, with a high chance that it doesn't pay off.

## Phase 3: Compiled plug-in (large)

**Architecture.** A framework-independent C++ DSP core, tested offline in this environment against the Phase 1 harness, wrapped by a plug-in framework. Candidates:

* **DPF:** permissively licensed, targets CLAP, VST3 and LV2. A cymbal synth in the earlier search results (BCE) was built with it.
* **JUCE:** the most widely used; VST3 is native and CLAP comes through the clap-juce-extensions project. Check the licence terms against how you plan to distribute.
* **Faust:** a good language for prototyping feedback networks, which can generate C++ for either framework.

The framework choice should be confirmed before starting. My default is DPF unless you prefer JUCE.

**Requirements.**

* Sample-accurate feedback with minimum delays of a few samples (allowing for interpolation), and times defined in milliseconds so tuning is sample-rate independent.
* Safety: output limiter, DC blocker, NaN and denormal guards, and a feedback gain ceiling.
* Parameters smoothed and exposed to host automation (all current sliders plus comb frequencies).
* Stereo input collapsed to mono as now, or a stereo option if wanted.
* Preset import for the existing `cymbal_presets.txt` format (36 lines of 34 values: 32 user slots and 4 factory presets).
* Host state saving so your own presets survive project reloads, which is untested in Plugdata.
* UI: a generic parameter UI first, then a custom panel with the comb tuning display.

**Who builds what.** I can write and test the DSP core and offline renders here (Linux). Building and signing Windows and macOS binaries needs either your machine or a CI service such as GitHub Actions, and I haven't verified how well I can set that up from this environment.

## Phase 4: Extended features (medium each, optional)

* **Serial comb mode** for the money-bag hat sound.
* **Ride bell:** a second loop and comb bank with crosstalk, as the tutor sketches.
* **Randomise and mutate** presets, built on the tuning generator.
* **Energy and velocity behaviour:** more control over how hits accumulate, informed by Phase 1 swell curves.

## Suggested order

1. Phase 1 harness (it informs everything else).
2. Phase 0 items 1 to 3 in Plugdata.
3. Phase 2 experiments chosen by the measurements.
4. Phase 3 compiled plug-in, once the model has settled enough that porting isn't repeated.
5. Phase 4 features.

Phase 3 can start in parallel after Phase 1, since the DSP core and its tests don't depend on the Plugdata experiments, but porting unsettled ideas risks doing the work twice.

## Risks

* **Mixing the combs may blur the tuning** that gives each cymbal its character. The coupling slider is designed so you can leave it at 0.
* **Nonlinearity inside resonators can run away.** Needs the safety layer from the start, not as an afterthought.
* **A mono guarantee is fragile** with chaotic loops, as the v6 bug showed. It stays a permanent regression test.
* **Reference fitting depends on reference quality** and risks overfitting one cymbal.
* **Distribution:** signing, installers and licences differ per platform and framework.

## Open questions

1. Target platforms (Windows, macOS, Linux) and DAWs?
2. CLAP, VST3, or both from day one?
3. Personal use, free release or commercial release? This affects the framework licence choice.
4. Do you have reference cymbal recordings you can use for fitting?
5. Keep the Plugdata version alongside the compiled one, or retire it later?
