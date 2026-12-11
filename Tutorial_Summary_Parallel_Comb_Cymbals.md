# Summary: "Synthesize Cymbals and Hi-Hats that sound REAL using PARALLEL COMB FILTERS" (YouTube netcpYINyBQ)

Purpose: give another session the tutorial's model and numbers cheaply. Based on the full transcript. Presenter's DAW is Logic; "symbol" in the transcript means cymbal.

## Core idea
A cymbal = (A) a stick transient that excites a **dispersion stage**, which feeds (B) a bank of **short-delay comb resonators**. A is the *response/energy conduction* and is never heard directly. B is the *audible sound*. The whole thing is a strange reverb: noise in, diffusion/smear, then many resonant delay lines. Goal is about 85-90% realism, "sounds dope", not a perfect copy. The model is admittedly imperfect.

## Stage 0: stick transient
- Short sine with extreme pitch envelope or FM, EQ'd to sound like a stick. Any synth or sample works.
- Ride: bright, loud, audible. Crash: not audible, low-frequency-rich (low saw, some decay, pitch envelope). A "soft mallet" is the same sound filtered. Velocity-sensitive, so repeated hits swell.
- Sent **pre-fader** to the dispersion bus and (optionally, in small amounts) direct to the resonators and the output.

## Stage 1: dispersion (bus feedback loop, ride/crash only)
Cymbal energy spreads, reflects and collapses into shorter waves. Harder hits produce higher frequencies (bloom/swell). Needs smear AND self-brightening, fused in one feedback loop:
1. Aux bus sends its output back to its own input bus. Needs DAW feedback routing (Reaper preference, Ableton send enable; Logic allows it; FL Studio can't, so use "easy mode").
2. Gain + sample delay in loop. Gain -6.1 dB with +6 dB send gives net -0.1 dB (stays just under unity). Delay sets loop time: more delay is lower/longer/larger-feeling. Plugin latency adds to it.
3. Two allpass filters (Airwindows PhaseNudge): one low coefficient, one high.
4. Vibrato in the loop (Melda MVibrato). Default: pattern "mess" with smoothing, depth about 15%, slow speed, giving chaotic even spread.
5. **Phase distortion** (Kilohearts): self phase modulation (amplitude mapped to delay time, filtered). It makes loud sound brighter, not louder. Has a built-in limiter (replaces the safety limiter). Controls: Drive = swell amount (like a velocity control), Tone = sensitivity and max brightness (low = gong, high = tiny splash), Normalize = swell consistency.
6. Limiter for safety. Use sample rate of 48 kHz or more and the smallest buffer (shorter feedback time).
Dispersion fader is down: it is not heard.

## Stage 2: resonators
- Dispersion output goes to comb filters (Melda MComb, 4 parallel combs per instance, 3 instances = 12). Combs are used because bus-feedback delay is limited by buffer and latency.
- **Dry nulling**: a comb passes the undelayed signal, which stacks up. Send the same input to an aux with polarity flipped, and sum it with each comb bus so the dry cancels. Keep NOTHING else on the comb buses (it breaks the null). Put filters, shifters and EQ on the resonator-sum buses after nulling.
- Tuning principles: slower delay = lower, looser modes. Lower-order modes use the whole mass (darker). Higher-order modes are messier. Typical: a few combs on low modes as a subharmonic stack or bunched near one fundamental, filtered darker; the rest spread out as higher harmonics, heavily highpassed.
- **Frequency shifter** after each comb group makes partials inharmonic. Presenter follows every MComb with one.
- Extra MComb on the whole output acts as a tone-colour filter.
- Low-pass inside MComb (acts as damping), high-pass in post (highpass inside MComb causes odd pitch from phase shift unless you want bell tones).
- Fixes: buzzing = lower that comb's feedback, shift it, or filter it. Flanging between combs = different delay offsets or allpasses on them. Harsh/mid-heavy = EQ heavily and highpass resonators.
- Final routing: resonator sums plus stick go to the symbol-out bus (EQ there).

## Per-type recipes
- **Hi-hat (easy mode, no feedback)**: replace stages 0-1 with a synth: short pitched oscillator (pitch envelope) plus noise (sizzle) into the combs. Chick: slight attack, noise decays faster than the oscillator. Open vs closed = comb feedback/decay and noise decay. "Money bag"/coin ring: set one MComb to **serial** mode, mix in.
- **Ride**: bright audible stick, LOW phase-distortion drive (stick bounces off the body and doesn't swell). Longer loop delay. Vibrato pattern "step" with a sine-ish stepped wave mixed slightly with "mess", depth about 4%, slow. Add a third allpass to blur buzz. Only a few resonators; bulk of the sound = 4 combs packed close with low feedback plus a frequency shifter. Small stick send to resonators helps attack. Bell = extra combs with very high feedback and lots of internal filtering, or a separate dispersion + resonator bank cross-talking.
- **Crash**: inaudible low-rich stick, HIGH drive, chaotic bright washy dispersion (avoid low growl: shorten stick decay), much more comb feedback, frequency shifters, extra comb in post. No darkening EQ on resonators (sounds dead).
- General: keep it simple, handful of resonators; bounce when it sounds good.

## Possible improvements he suggests (untried)
Bidirectional delay lines, cross-feeding resonators, a dispersion chain per resonator (Max/Ableton racks). His tests found feeding all combs into each other sounded bad, so each feedback path is independent.

## Appendix: how this was implemented (Plugdata, CombCymbal_v6.pd)
Audio in (the stick, from another synth) mono-summed, sent to: wash loop (`exc`), combs (`direct`), output (`body`). Loop = delay + 3 allpasses + 3-sine vibrato + self-PM delay (`drive`, `tone`) + limiter, run twice (L/R); `spread` offsets the PM delay per side (0 = mono). 12 feedback combs (T60 `decay`, damping lowpass, per-comb frequency boxes) in 3 banks, each bank with a Hilbert frequency shifter (`shift` x0.31/-0.67/1.0) and highpass; final tone comb (+ 1.7 ms feedforward) and output HP. Dry nulling is unnecessary there (wet-only read taps). Not implemented: serial combs, ride bell, dispersion-stage sample-rate/buffer concerns. Presets: 4 cymbal types x (factory + 8 user slots), stored in the patch.
