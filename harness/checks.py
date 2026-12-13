"""Regression checks and the factory-preset report. Each check returns (ok, detail)."""
import os
import numpy as np
import pdrender as P
import metrics as M

CLIP_DB = 20 * np.log10(0.95)  # the patch hard-clips its output at 0.95


def _setup(ty, *extra):
    return P.msg(-0.2, f"type {ty}", "slot 0", *extra)


def mono_at_zero(patch):
    """With spread 0 from the start, left and right must be bit-identical."""
    out = []
    for ty in (2, 3):
        sr = 48000
        r = P.render(patch, 3.0, sr, P.exciter(P.TYPE_EXCITER[ty], sr),
                     [_setup(ty), P.msg(-0.1, "spread-in 0"), P.hit(0.05), P.hit(0.4), P.hit(0.8)])
        d = float(np.abs(r.L - r.R).max())
        out.append((d == 0.0 and M.peak_db(r.L) > -60, f"type {ty}: max|L-R| = {d:.3g}, peak {M.peak_db(r.L):.1f} dB"))
    return out


def mono_after_rehit(patch, limit_db=-60.0):
    """Wide ringing, then spread 0 and fast comb decay; a re-hit must come out mono (the regression the
    coupled right-hand loop fixed). Measured 6.05 to 7.0 s, after the old comb tails have died."""
    out = []
    for ty in (2, 3):
        sr = 48000
        r = P.render(patch, 8.0, sr, P.exciter(P.TYPE_EXCITER[ty], sr),
                     [_setup(ty), P.hit(0.05), P.msg(1.5, "spread-in 0", "decay-in 0.3"), P.hit(6.0)])
        wide = M.stereo(r.L, r.R, sr, 0.3, 1.3)[1]
        sm = M.stereo(r.L, r.R, sr, 6.05, 7.0)[1]
        out.append((sm <= limit_db and wide > -20, f"type {ty}: side/mid {wide:.1f} dB while wide, {sm:.1f} dB after re-hit (limit {limit_db})"))
    return out


def width_present(patch):
    """Factory ride and crash must still be audibly wide (guards against spread silently doing nothing)."""
    out = []
    for ty in (2, 3):
        sr = 48000
        r = P.render(patch, 2.0, sr, P.exciter(P.TYPE_EXCITER[ty], sr), [_setup(ty), P.hit(0.05)])
        corr, sm = M.stereo(r.L, r.R, sr, 0.15, 1.5)
        out.append((corr < 0.6, f"type {ty}: correlation {corr:.2f}, side/mid {sm:.1f} dB"))
    return out


def factory_levels(patch):
    """Every factory type is audible and stays under the output clipper with the standard excitation."""
    out = []
    for ty in range(4):
        sr = 48000
        r = P.render(patch, 3.0, sr, P.exciter(P.TYPE_EXCITER[ty], sr), [_setup(ty), P.hit(0.05)])
        pk = M.peak_db(np.stack([r.L, r.R]))
        out.append((-40 < pk < CLIP_DB - 0.01, f"type {ty}: peak {pk:.1f} dB (clipper at {CLIP_DB:.2f})"))
    return out


def stability(patch, tail_drop_db=20.0):
    """Extreme settings, 120 random hits in 8 s: output stays finite and under the clipper, and the wash
    decays rather than self-oscillating once hits stop."""
    out = []
    sr = 48000
    extremes = {
        "max feedback": ["drive-in 3", f"wash-in {P.wash_pos(0.995):.4f}", "decay-in 8", "vib-in 1", "ap3-in 0.9", "shift-in 400", "exc-in 1",
                         "direct-in 1", "body-in 1", "input-in 2", "level-in 1", "spread-in 0.25", "tone-in 12000", "loop-in 12"],
        "short loop, high pitch": ["drive-in 3", f"wash-in {P.wash_pos(0.995):.4f}", "decay-in 8", "pitch-in 2", "loop-in 1.5", "exc-in 1",
                                   "direct-in 1", "input-in 2", "level-in 1", "spread-in 0.25"],
        "low pitch": ["drive-in 1", f"wash-in {P.wash_pos(0.995):.4f}", "decay-in 8", "pitch-in 0.5", "exc-in 1", "input-in 2", "level-in 1"],
    }
    rng = np.random.default_rng(7)
    times = np.sort(rng.uniform(0.1, 8.0, 120))
    vels = rng.uniform(0.2, 1.0, 120)
    for name, msgs in extremes.items():
        ev = [_setup(3), P.msg(-0.1, *msgs)] + [P.hit(float(t), float(v)) for t, v in zip(times, vels)]
        r = P.render(patch, 30.0, sr, P.exciter("crash", sr), ev)
        x = np.stack([r.L, r.R])
        fin = bool(np.isfinite(x).all())
        pk = M.peak_db(x) if fin else float("nan")
        busy = M.rms_db(x[:, int(6 * sr):int(8 * sr)])
        tail = M.rms_db(x[:, int(28 * sr):int(30 * sr)])
        out.append((fin and pk <= CLIP_DB + 0.01 and tail <= busy - tail_drop_db,
                    f"{name}: finite={fin}, peak {pk:.1f} dB, rms {busy:.1f} dB busy -> {tail:.1f} dB after 20 s of silence"))
    return out


def sample_rates(patch):
    """Stable, audible and mono-at-zero at 44.1, 48, 96 and 192 kHz."""
    out = []
    for sr in (44100, 48000, 96000, 192000):
        ex = P.exciter("crash", sr)
        r = P.render(patch, 3.0, sr, ex, [_setup(3), P.hit(0.05)])
        z = P.render(patch, 3.0, sr, ex, [_setup(3), P.msg(-0.1, "spread-in 0"), P.hit(0.05)])
        pk = M.peak_db(np.stack([r.L, r.R]))
        d = float(np.abs(z.L - z.R).max())
        out.append((np.isfinite(pk) and -40 < pk < CLIP_DB + 0.01 and d == 0.0, f"{sr} Hz: peak {pk:.1f} dB, spread-0 max|L-R| {d:.3g}"))
    return out


def preset_roundtrip(patch):
    """Save a user slot, switch away, switch back: values return (tilt included). Export writes 36 lines of 29 numbers,
    with the saved tilt as the last number of the saved slot's line."""
    sr = 48000
    ev = [_setup(3), P.msg(0.0, "slot 3"),
          P.msg(0.1, "decay-in 6.5", "f0-in 222", "tilt-in 0.75", "bank-save bang", "bank-export bang"),
          P.msg(0.3, "decay-in 1", "f0-in 150", "tilt-in -0.5"), P.msg(0.4, "slot 0"), P.msg(0.5, "slot 3")]
    r = P.render(patch, 1.0, sr, None, ev, probes=["decay", "f0", "tilt"], keep_dir=True)
    dec = [v for n, v in r.probes if n == "decay"]
    f0 = [v for n, v in r.probes if n == "f0"]
    tl = [v for n, v in r.probes if n == "tilt"]
    back = dec[-3:] == [1.0, 3.5, 6.5] and f0[-3:] == [150.0, 103.0, 222.0] and tl[-3:] == [-0.5, 0.0, 0.75]
    path = os.path.join(r.dir, "cymbal_presets.txt")
    lines = open(path).read().split("\n") if os.path.exists(path) else []
    lines = [l for l in lines if l.strip()]
    ok_file = (len(lines) == 36 and all(len(l.replace(";", "").split()) == 29 for l in lines)
               and float(lines[3 * 8 + 3 - 1].replace(";", "").split()[-1]) == 0.75)
    import shutil; shutil.rmtree(r.dir, ignore_errors=True)
    return [(back, f"slot switching: decay {dec[-3:]}, f0 {f0[-3:]}, tilt {tl[-3:]}"),
            (ok_file, f"export: {len(lines)} lines")]


def wash_curve(patch):
    """The wash slider is logarithmic in the loss (1 - gain): position 0 is off, 1 gives gain 0.996, and each equal step
    in position multiplies the loss by the same factor, so the sweet spot near 1 gets the travel."""
    out = []
    for w in (0.0, 0.3, 0.5, 0.8, 1.0):
        r = P.render(patch, 0.2, 48000, None, [P.msg(0.0, f"wash-in {w}")], probes=["fbg"])
        got = ([v for n, v in r.probes if n == "fbg"] or [float("nan")])[-1]
        want = 0.0 if w == 0 else 1 - 0.2 * 0.02 ** w
        out.append((abs(got - want) < 2e-6, f"position {w}: loop gain {got:.6f} (want {want:.6f})"))
    return out


def decay_tilt(patch):
    """Comb decay per bank: bank 1 rings for `decay`, bank 2 for decay x 2^-tilt, bank 3 for decay x 2^-2tilt (so tilt 0
    gives three equal banks, the neutral setting). A larger tilt must also shorten the audible tail."""
    out = []
    names = ["decay-b1", "decay-b2", "decay-b3"]
    for dec, tilt in ((2.0, 0.0), (2.0, 1.0), (2.0, -1.0), (0.5, 2.0)):
        r = P.render(patch, 0.3, 48000, None, [P.msg(0.0, f"decay-in {dec}", f"tilt-in {tilt}")], probes=names)
        got = [([v for n, v in r.probes if n == k] or [float("nan")])[-1] for k in names]
        want = [dec, dec * 2 ** -tilt, dec * 2 ** (-2 * tilt)]
        ok = all(abs(g - w) <= 1e-4 * w for g, w in zip(got, want))
        out.append((ok, f"decay {dec}, tilt {tilt:+}: bank decays {got} (want {want})"))
    sr = 48000
    for ty in (2, 3):
        lv = []
        for tilt in (-1, 0, 1):
            r = P.render(patch, 3.5, sr, P.exciter(P.TYPE_EXCITER[ty], sr), [_setup(ty, f"tilt-in {tilt}"), P.hit(0.05)])
            seg = r.L[2 * sr:3 * sr]
            lv.append(10 * np.log10(float((seg ** 2).mean()) + 1e-20))
        ok = lv[0] - lv[1] > 1.5 and lv[1] - lv[2] > 1.5
        out.append((ok, f"type {ty}: tail level 2 to 3 s at tilt -1/0/+1 = {lv[0]:.1f}/{lv[1]:.1f}/{lv[2]:.1f} dB (each step must drop > 1.5)"))
    return out


def docs_current(patch):
    """Every CombCymbal*.pd named in the documents exists, and the documents name the patch in the repo."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    import glob, re
    text = "".join(open(f, encoding="utf-8").read() for f in glob.glob(os.path.join(root, "*.md")))
    named = set(re.findall(r"CombCymbal\w*\.pd", text))
    missing = sorted(n for n in named if not os.path.exists(os.path.join(root, n)))
    here = os.path.basename(patch)
    return [(not missing and here in named, f"docs name {sorted(named)}; missing files: {missing}; patch under test {here}")]


CHECKS = [docs_current, mono_at_zero, mono_after_rehit, width_present, factory_levels, preset_roundtrip, wash_curve, decay_tilt, sample_rates, stability]


def report(patch, sr=48000):
    """Single-hit and hit-train metrics for each factory type."""
    rows = {}
    names = ["closed", "open", "ride", "crash"]
    for ty in range(4):
        ex = P.exciter(P.TYPE_EXCITER[ty], sr)
        r = P.render(patch, 16.0, sr, ex, [_setup(ty), P.hit(0.05)])
        s = M.summary(r.L, r.R, sr, 0.05)
        ht = [0.05 + 0.1 * k for k in range(8)]
        t = P.render(patch, 3.0, sr, ex, [_setup(ty)] + [P.hit(h, 0.7) for h in ht])
        s["swell_db_per_hit"] = M.swell((t.L + t.R) / 2, sr, ht)
        s["centroid_after_train_hz"] = round(M.centroid_at((t.L + t.R) / 2, sr, ht[-1] + 0.15))
        rows[names[ty]] = _plain(s)
    return rows


def _plain(o):
    if isinstance(o, dict):
        return {(f"{k[0]}-{k[1]}Hz" if isinstance(k, tuple) else str(k)): _plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_plain(v) for v in o]
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    return o
