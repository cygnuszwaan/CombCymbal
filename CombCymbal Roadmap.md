# CombCymbal: current state and roadmap

**Read first. Keep this file current.** Rules for whoever changes the project (human or AI):
- Update this file in the same change as any change to the patch, the harness or the plan.
- Record the present state only. No changelog and no history: when work finishes, move it from the roadmap into "Current state" (briefly) or delete it.
- Keep a pitfall only while it is an active regression risk and say which check guards it. Delete it when the risk is gone.
- Reference material for the source tutorial is `Tutorial_Summary_Parallel_Comb_Cymbals.md` (static; do not duplicate it here).
- Do not write code or presets to stay compatible with earlier preset files until the owner says otherwise; changing the preset format or how existing presets sound is acceptable at this stage.
- `python harness/run.py tests` must pass before a change is called done; its `docs_current` check catches doc/patch filename drift.

## Current state

**Product.** A Plugdata/vanilla-Pd patch, `CombCymbal_v6b.pd`, modelling one cymbal per instance with the tutorial's method. Audio in (the stick transient, supplied by a separate synth), audio out (stereo). No MIDI.

**Signal path.** Input is summed to mono and trimmed (`input`), then sent to the wash loop (`exc`), the combs (`direct`) and the output (`body`). Each channel has a wash loop: delay (`loop`) with slow vibrato (`vib`), three allpasses (`ap3` sets the third), self phase distortion (`drive`, `tone`) and a limiter, with loop gain `fbg` (set by the `wash` slider: position 0 is off, otherwise the loss 1 - gain runs log from 0.2 at position 0 to 0.004 at position 1, so equal travel gives equal ratios of loss). Its output feeds 12 feedback combs in 3 banks (frequencies `f0` to `f11`, retune `pitch`, damping `damp`). Ring time is per bank: bank 1 rings for `decay` seconds, bank 2 for `decay` x 2^-`tilt` and bank 3 for `decay` x 2^-2`tilt` (`tilt` -1 to 2; 0 makes the banks equal, positive shortens the upper banks, negative lengthens them; all factory presets ship at 0). Each bank has a highpass (`hp`) and a Hilbert frequency shifter (`shift`, bank multipliers 0.31, -0.67, 1.0). A final tone comb, highpass and `level` follow, with a hard clip at 0.95.

**Stereo.** Left and right run separate loops and comb banks. Width comes only from `spread` (0 to 0.25 ms, offset of the phase-distortion delay in opposite directions). The right loop's feedback is pulled toward the left's as `spread` approaches 0 (fully coupled at 0, independent from 0.05 ms), so 0 is true mono even after wide ringing. Comb tails from before the change fade by the comb decay time.

**Tuning generator.** Beside the comb frequencies: `low`, `high` (Hz), `jitter` (0 to 1) and `seed`, a `generate` button and a `next seed` button (adds 1, then generates), plus a lock tickbox per comb. It writes only `f0` to `f11`, so the wash and every other control stay as they are. Comb i gets `low + (high - low)/11 * (i + jitter * (u - 0.5))` with `u` from 0 to 1 drawn from the seed, so jitter 0 is exactly even, full jitter keeps the combs sorted (banks keep their low, mid and high roles), and the same seed always gives the same tuning on any platform (an integer-exact generator, not Pd's `random`). Results are clamped to 30 to 680 Hz. Locked combs are skipped. Defaults at load: low 100, high 660, jitter 0.5, seed 0. Tuning is saved with the preset like any other `f` value; the generator settings and locks are not saved.

**Presets.** TYPE (closed, open, ride, crash) and SLOT (0 factory, 1 to 8 user) load immediately. A text bank saved inside the patch (36 lines of 29 numbers: 32 user slots, then 4 factory rows) holds them; SAVE writes the current knobs into the selected user slot; EXPORT/IMPORT use `cymbal_presets.txt` beside the patch. Column order: `loop drive tone vib wash decay shift damp hp level body exc direct ap3 pitch f0 to f11 spread tilt` (`wash` is the slider position, not the gain).

**Known limits.** Vanilla Pd cannot run a feedback delay shorter than one 64-sample block, so comb frequencies above about 690 Hz are clamped. The sliders are not mapped to DAW automation. Saved user presets inside a DAW project are untested. Tunings are set by ear. The only nonlinearity sits upstream of the combs. **Wash swells:** the loop's real round trip is tens of ms (the three allpasses add group delay), so `fbg` 0.992 rings about 25 s, and with vibrato in a near-unity loop the level undulates by several dB over seconds, independently per channel once `spread` is 0.05 ms or more (the right loop's feedback is fully independent there). Roughly smooth below `fbg` 0.95, or at 0.97 with `vib` 0.1 or less. The factory crash (`fbg` 0.992, `vib` 0.5) ships in the swelling regime. Coupling the right loop's feedback partly to the left's aligns the swells but narrows the stereo image (stereo correlation 0.16 today, 0.6 at 70 % independence, 0.83 at 50 %).

**Harness (`harness/`).** Needs Python 3 with numpy and vanilla Pd 0.54 or newer (`pd` on PATH, or set `PD`; on macOS `PD=/Applications/Pd-0.57-0.app/Contents/Resources/bin/pd`). The patch is copied to a temp folder with its `dac~` and `adc~ 1 2` swapped for taps, so the patch must keep exactly one of each. Run from the repo root (whole suite takes a few seconds):
- `python harness/run.py tests [check ...]` runs the regression checks and exits 1 on failure.
- `python harness/run.py report [--json FILE]` prints peak, T60 per octave band, brightness over time, stereo figures and a hit-train swell curve for each factory type.
- `python harness/run.py compare REF.wav --type N [--tilt T]` prints the same figures for a reference recording and the patch side by side. The patch is excited by stand-in transients (`pdrender.exciter`), not the reference's own attack; `--tilt` overrides the preset's decay tilt for the patch render.
- Options: `--patch FILE` (default: the last `CombCymbal*.pd` by name), `--sr RATE`.
- Metric limits: T60 comes from the -5 to -25 dB span of band energy and is left blank if the tail is too long for the render; brightness is a plain spectral centroid.

Checks and what each protects: `mono_at_zero` (bit-identical channels at spread 0), `mono_after_rehit` (wide ringing, then spread 0, then a re-hit is mono to -60 dB), `width_present` (factory ride and crash stay wide), `factory_levels` (each type audible and below the clipper; the crash peaks within about 0.3 dB of it), `preset_roundtrip` (slot save/switch/reload including tilt, 36-line export of 35 numbers), `tuning_generator` (even spacing at jitter 0, sorted and bounded at full jitter, seed repeatability, locks, next seed, writes only the comb frequencies, extreme tuning stays finite and under the clipper), `wash_curve` (slider position to loop gain, log in the loss), `decay_tilt` (bank decays equal decay x 2^-n x tilt exactly, and the tail level falls as tilt rises, on ride and crash), `sample_rates` (44.1 to 192 kHz), `stability` (extreme settings, 120 random hits, finite, clipped, and decaying afterwards), `docs_current`.

## Active regression risks
- **Mono at spread 0.** Any change to the wash loop or the right-hand feedback coupling can reintroduce stereo that persists through re-excitation (guarded by `mono_after_rehit`).
- **New controls need a value at load.** A slider that no preset sets must have its init flag on, or its path is silent (the `input` slider; guarded indirectly by `factory_levels`).
- **Preset format.** Changing the column order or count of the text bank breaks saved and exported presets (guarded by `preset_roundtrip`).
- **Output ceiling.** Crash is close to the 0.95 clipper with the standard test excitation; raising gain anywhere trips `factory_levels`.

## Roadmap (remaining work)

**Phase 0: quick wins in the patch (small).** Works within the 64-sample limit.
1. Coupling slider: morph the 12 combs from independent to a feedback delay network with a lossless mixing matrix and per-line damping. Needs listening tests, since mixing may blur the tuning.
2. Optional: flush comb tails to mono at spread 0.

**Phase 1 remainder: reference fitting (needs reference recordings you can use).** Automatic search over comb tunings, decay, tilt, shift and loop settings to match a reference's long-term spectrum and decay, using `compare`'s metrics. The result is a starting preset to refine by ear. Also: let the harness render a compiled core as well as the patch, so the same checks cover Phase 3.

**Phase 2: model research (medium).** Prototype in Pd where it fits, otherwise in the C++ core; keep only what helps by the metrics and by ear.
- Nonlinearity inside the resonators (small amplitude-dependent delay wobble per comb bank; needs a limiter and gain ceiling).
- Long allpass cascade for plate-like dispersion (CPU cost against audible gain; the loop runs once per channel).
- Feedback delay network refinements if the coupling slider proves useful.
- Stereo design: keep width an emergent property of two loops or make it explicit; keep the mono guarantee either way.
- Waveguide (bidirectional delay) experiments; research only, low odds.

**Phase 3: compiled CLAP/VST3 (large).** Why: sample-accurate feedback (delays of a few samples), room for heavier models, host automation and state saving. Plan: framework-independent C++ DSP core tested offline with this harness, wrapped by DPF (default; permissive licence, CLAP/VST3/LV2) or JUCE with clap-juce-extensions (check licence against distribution plans); Faust is useful for prototyping feedback networks. Requirements: delays defined in ms and clamped to a few samples, output limiter, DC blocker, NaN/denormal guards, smoothed and automatable parameters (all sliders and comb frequencies), mono-sum input, import of `cymbal_presets.txt`, host state saving, generic UI first and a custom tuning panel later. Signed Windows/macOS builds need the maintainer's machine or CI.

**Phase 4: extras (optional).** Serial comb mode (money-bag hat), ride bell (second loop and comb bank with crosstalk), randomise/mutate presets, more control over hit accumulation.

**Order.** Phase 0 item 1, then Phase 1 remainder, then Phase 2 experiments chosen by the metrics, then Phase 3 once the model has settled, then Phase 4.

## Open decisions
How the crash and ride wash should behave: tune `wash` and `vib` out of the swelling regime, keep slow swells as a feature (then decide how to make them correlated between channels without losing width, for example a shared wash with the right comb bank detuned), or express wash length in seconds.

Target platforms and DAWs; CLAP, VST3 or both first; distribution (personal, free, commercial; affects framework licence); whether reference recordings are available; whether the Pd version continues alongside the compiled one.
