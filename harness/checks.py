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
    decays rather than self-oscillating once hits stop. With the ring EQ boosted the tails are far longer, so those cases
    get 60 s instead of 30 before the tail is measured."""
    out = []
    sr = 48000
    extremes = {
        "max feedback": ["drive-in 3", f"wash-in {P.wash_pos(0.995):.4f}", "decay-in 8", "vib-in 1", "ap3-in 0.9", "shift-in 400", "exc-in 1",
                         "direct-in 1", "body-in 1", "input-in 2", "level-in 1", "spread-in 0.25", "tone-in 12000", "loop-in 12"],
        "short loop, high pitch": ["drive-in 3", f"wash-in {P.wash_pos(0.995):.4f}", "decay-in 8", "pitch-in 2", "loop-in 1.5", "exc-in 1",
                                   "direct-in 1", "input-in 2", "level-in 1", "spread-in 0.25"],
        "max ring": ["drive-in 3", f"wash-in {P.wash_pos(0.995):.4f}", "decay-in 8", "exc-in 1", "direct-in 1", "input-in 2", "level-in 1",
                     "spread-in 0.25"] + [f"q{i}-in 4" for i in range(12)],
        "low pitch": ["drive-in 1", f"wash-in {P.wash_pos(0.995):.4f}", "decay-in 8", "pitch-in 0.5", "exc-in 1", "input-in 2", "level-in 1"],
    }
    for name in ("max feedback", "max ring"):
        extremes[name + ", coupled"] = extremes[name] + ["couple-in 1"]
    for name in ("max feedback", "max ring", "max ring, coupled", "low pitch"):
        extremes[name + ", eq boost"] = extremes[name] + ["eqgain-in 4", "eqfreq-in 400", "eqq-in 0.3"]
    rng = np.random.default_rng(7)
    times = np.sort(rng.uniform(0.1, 8.0, 120))
    vels = rng.uniform(0.2, 1.0, 120)
    for name, msgs in extremes.items():
        ev = [_setup(3), P.msg(-0.1, *msgs)] + [P.hit(float(t), float(v)) for t, v in zip(times, vels)]
        dur = 60 if "eq boost" in name else 30
        r = P.render(patch, float(dur), sr, P.exciter("crash", sr), ev)
        x = np.stack([r.L, r.R])
        fin = bool(np.isfinite(x).all())
        pk = M.peak_db(x) if fin else float("nan")
        busy = M.rms_db(x[:, int(6 * sr):int(8 * sr)])
        tail = M.rms_db(x[:, int((dur - 2) * sr):int(dur * sr)])
        out.append((fin and pk <= CLIP_DB + 0.01 and tail <= busy - tail_drop_db,
                    f"{name}: finite={fin}, peak {pk:.1f} dB, rms {busy:.1f} dB busy -> {tail:.1f} dB after {dur - 10} s of silence"))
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
    """Save a user slot, switch away, switch back: values return (tilt, ring multipliers, coupling, ring EQ and mutes
    included). Export writes 36 lines of 57 numbers, with the saved tilt at column 29, q3 at column 33, couple at 42,
    eqfreq, eqgain and eqq at 43 to 45 and mute2 at 48 of the saved slot's line."""
    sr = 48000
    ev = [_setup(3), P.msg(0.0, "slot 3"),
          P.msg(0.1, "decay-in 6.5", "f0-in 222", "tilt-in 0.75", "q3-in 2.5", "couple-in 0.6", "eqfreq-in 1234", "eqgain-in 1.5", "eqq-in 4", "mute2-in 1", "bank-save bang", "bank-export bang"),
          P.msg(0.3, "decay-in 1", "f0-in 150", "tilt-in -0.5", "q3-in 0.4", "couple-in 0.2", "eqfreq-in 500", "eqgain-in -1", "eqq-in 1", "mute2-in 0"), P.msg(0.4, "slot 0"), P.msg(0.5, "slot 3")]
    r = P.render(patch, 1.0, sr, None, ev, probes=["decay", "f0", "tilt", "q3", "couple", "eqfreq", "eqgain", "eqq", "mute2"], keep_dir=True)
    dec = [v for n, v in r.probes if n == "decay"]
    f0 = [v for n, v in r.probes if n == "f0"]
    tl = [v for n, v in r.probes if n == "tilt"]
    q3 = [v for n, v in r.probes if n == "q3"]
    cp = [round(v, 4) for n, v in r.probes if n == "couple"]
    eq = [[v for n, v in r.probes if n == k][-3:] for k in ("eqfreq", "eqgain", "eqq", "mute2")]
    back = (eq == [[500, 3000, 1234], [-1, 0, 1.5], [1, 2, 4], [0, 0, 1]] and cp[-3:] == [0.2, 0.0, 0.6] and dec[-3:] == [1.0, 3.5, 6.5] and f0[-3:] == [150.0, 103.0, 222.0] and tl[-3:] == [-0.5, 0.0, 0.75]
            and q3[-3:] == [0.4, 1.0, 2.5])
    path = os.path.join(r.dir, "cymbal_presets.txt")
    lines = open(path).read().split("\n") if os.path.exists(path) else []
    lines = [l for l in lines if l.strip()]
    row = lambda l: l.replace(";", "").split()
    ok_file = (len(lines) == 36 and all(len(row(l)) == 57 for l in lines)
               and float(row(lines[3 * 8 + 3 - 1])[28]) == 0.75 and float(row(lines[3 * 8 + 3 - 1])[32]) == 2.5
               and abs(float(row(lines[3 * 8 + 3 - 1])[41]) - 0.6) < 1e-4
               and [float(v) for v in row(lines[3 * 8 + 3 - 1])[42:45]] == [1234, 1.5, 4] and float(row(lines[3 * 8 + 3 - 1])[47]) == 1)
    import shutil; shutil.rmtree(r.dir, ignore_errors=True)
    return [(back, f"slot switching: decay {dec[-3:]}, f0 {f0[-3:]}, tilt {tl[-3:]}, q3 {q3[-3:]}, couple {cp[-3:]}, eq and mute2 {eq}"),
            (ok_file, f"export: {len(lines)} lines of {sorted({len(row(l)) for l in lines})} numbers")]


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


def tuning_generator(patch):
    """Tuning generator: jitter 0 gives exactly even spacing; full jitter stays sorted and within half a spacing of the
    even grid; a seed always gives the same tuning and another seed a different one; locked combs keep their value; 'next
    seed' adds exactly 1 and matches typing that seed; it writes only f0 to f11 (wash, decay and tilt see no messages);
    and an extreme generated tuning still renders finite and under the clipper."""
    out = []
    fs = [f"f{i}" for i in range(12)]
    other = ["fbg", "decay", "tilt", "vib", "drive", "shift"] + [f"q{i}" for i in range(12)]
    qs = [f"q{i}" for i in range(12)]

    def go(*groups, probes=()):
        ev = [P.msg(0.05 * k, *g) for k, g in enumerate(groups)]
        r = P.render(patch, 0.5, 48000, None, ev, probes=fs + ["genseed"] + list(probes))
        get = lambda n: [v for k, v in r.probes if k == n]
        return [(get(n) or [float("nan")])[-1] for n in fs], get, r

    def p(jit, seed, lo=100, hi=650):
        return (f"genlo-in {lo}", f"genhi-in {hi}", f"genjit-in {jit}", f"genseed-in {seed}")

    v, _, _ = go(p(0, 3), ("gen-go bang",))
    out.append((all(abs(a - (100 + 50 * i)) < 1e-3 for i, a in enumerate(v)), f"jitter 0: {[round(x, 1) for x in v]}"))
    v, _, _ = go(p(1, 3), ("gen-go bang",))
    d = 50
    ok = v == sorted(v) and all(abs(a - (100 + d * i)) <= d / 2 + 1e-3 for i, a in enumerate(v))
    out.append((ok, f"jitter 1: sorted and within half a spacing of even: {[round(x, 1) for x in v]}"))
    v2, _, _ = go(p(1, 3), ("gen-go bang",)); v3, _, _ = go(p(1, 4), ("gen-go bang",))
    out.append((v2 == v and v3 != v, f"seed 3 repeats exactly: {v2 == v}; seed 4 differs: {v3 != v}"))
    vl, get, _ = go(p(1, 6) + ("lock5 1",), ("gen-go bang",))
    vu, _, _ = go(p(1, 6), ("gen-go bang",))
    kept = get("f5")[-1] == get("f5")[0]
    out.append((kept and vl[5] != vu[5] and all(a == b for i, (a, b) in enumerate(zip(vl, vu)) if i != 5),
                f"lock on comb 5: f5 stays {get('f5')[-1]} (unlocked run gives {vu[5]:.1f}); the other 11 are unaffected"))
    vn, getn, _ = go(p(1, 5), ("gen-next bang",)); vd, _, _ = go(p(1, 6), ("gen-go bang",))
    seeds = getn("genseed")
    out.append((seeds[-1] == 6 and seeds[-2] == 5 and vn == vd, f"next seed: {seeds[-2]:.0f} -> {seeds[-1]:.0f}, same tuning as typing 6: {vn == vd}"))
    _, ga, _ = go(p(1, 5), ("gen-go bang",), probes=other); _, gb, _ = go(p(1, 5), probes=other)
    out.append((all(ga(n) == gb(n) for n in other) and ga("genseed") == gb("genseed"),
                "generating (ring spread 0) sends nothing to wash, decay, tilt, vibrato, drive, shift, any ring multiplier or the seed"))
    # ring spread: q_i = 2^(2 s (2 v - 1)) with v the integer-exact generator state (seed -> 17 + i steps of x*75+74 mod 65537)
    def lcg(seed, n):
        x = abs(int(seed)) % 65537
        for _ in range(n):
            x = (x * 75 + 74) % 65537
        return x

    def rq(seed, s):
        return [2 ** (2 * s * (2 * lcg(seed, 17 + i) / 65537 - 1)) for i in range(12)]

    def gq(seed, s, extra=()):
        vq, get, _ = go(p(1, seed) + (f"genring-in {s}",) + tuple(extra), ("gen-go bang",), probes=qs)
        return vq, [(get(n) or [float("nan")])[-1] for n in qs], get
    vf0, _, _ = go(p(1, 7), ("gen-go bang",))
    for s in (0.5, 1.0):
        vf, q, _ = gq(7, s)
        want = rq(7, s)
        ok = all(abs(a - b) <= 2e-4 * b for a, b in zip(q, want)) and vf == vf0 and all(0.25 - 1e-6 <= a <= 4 + 1e-6 for a in q)
        out.append((ok, f"ring spread {s}: q = {[round(a, 2) for a in q]} (matches 2^(2s(2v-1)) from the seed: {all(abs(a - b) <= 2e-4 * b for a, b in zip(q, want))}; "
                        f"frequencies identical to spread 0: {vf == vf0})"))
    _, qa, _ = gq(7, 1.0); _, qb, _ = gq(7, 1.0); _, qc, _ = gq(8, 1.0)
    out.append((qa == qb and qa != qc, f"ring spread: seed 7 repeats exactly: {qa == qb}; seed 8 differs: {qa != qc}"))
    _, ql, _ = gq(7, 1.0, ("lock4 1",)); _, qu, _ = gq(7, 1.0)
    out.append((abs(ql[4] - 1.0) < 1e-9 and ql[4] != qu[4] and all(a == b for i, (a, b) in enumerate(zip(ql, qu)) if i != 4),
                f"lock on comb 4 keeps its ring multiplier at {ql[4]} (unlocked run gives {qu[4]:.2f}); the other 11 are unaffected"))
    _, qz, _ = gq(7, 0.0)
    out.append((qz == [1.0] * 12, f"ring spread back at 0: q stays {sorted(set(qz))}"))
    sr = 48000
    ev = [_setup(3), P.msg(0.0, "genlo-in 30", "genhi-in 680", "genjit-in 1", "genseed-in 11", "genring-in 1", "gen-go bang"), P.hit(0.05)]
    r = P.render(patch, 4.0, sr, P.exciter(P.TYPE_EXCITER[3], sr), ev)
    pk = float(max(np.abs(r.L).max(), np.abs(r.R).max()))
    out.append((bool(np.isfinite(r.L).all() and np.isfinite(r.R).all()) and pk < 1.0, f"extreme generated tuning and ring spread 1 on the crash: finite, peak {20 * np.log10(pk):.1f} dB"))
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


def _t60(x, sr, t0=1.0, t1=3.0):
    """Decay time (-60 dB) from a straight line fitted to 0.25 s window levels between t0 and t1 seconds."""
    ts, db = [], []
    k = t0
    while k + 0.25 <= t1 + 1e-9:
        seg = x[int(k * sr):int((k + 0.25) * sr)]
        ts.append(k + 0.125); db.append(10 * np.log10(float((seg ** 2).mean()) + 1e-30)); k += 0.25
    return -60.0 / float(np.polyfit(ts, db, 1)[0])


def ring_multiplier(patch):
    """Per-comb ring multiplier q: every factory type loads with all twelve at 1; with the other eleven combs at the
    shortest ring (q 0.1) and no wash, the one comb left ringing decays in decay x bank factor x q seconds (bank factor
    2^-tilt for bank 2, so tilt still applies), in both channels, whichever of q and decay is set first."""
    out = []
    qn = [f"q{i}" for i in range(12)]
    ok, seen = True, []
    for ty in range(4):
        r = P.render(patch, 0.2, 48000, None, [_setup(ty)], probes=qn)
        last = [([v for n, v in r.probes if n == k] or [float("nan")])[-1] for k in qn]
        ok &= last == [1.0] * 12
        seen.append(sorted(set(last)))
    out.append((ok, f"factory types 0 to 3 load every q at {seen}"))
    iso = ["exc-in 0", "body-in 0", "direct-in 1", "drive-in 0", "wash-in 0", "hp-in 50", "shift-in 0", "pitch-in 1",
           "level-in 1", "input-in 1", "damp-in 18000"]
    sr = 48000
    # (comb, Hz, q, decay, tilt, wanted ring time, q first)
    for k, f, q, dec, tilt, want, qfirst in ((0, 200, 0.5, 4, 0, 2.0, False), (0, 200, 4, 1, 0, 4.0, False), (0, 200, 4, 1, 0, 4.0, True),
                                             (0, 200, 2, 2, 0, 4.0, False), (7, 300, 2, 4, 1, 4.0, False)):
        others = [f"q{i}-in 0.1" for i in range(12) if i != k]
        mine = [f"q{k}-in {q}"]
        rest = [f"decay-in {dec}", f"tilt-in {tilt}", f"f{k}-in {f}"]
        msgs = iso + others + (mine + rest if qfirst else rest + mine)
        r = P.render(patch, 4.0, sr, P.exciter("hat", sr), [_setup(3), P.msg(-0.1, *msgs), P.hit(0.05)])
        tl, tr = _t60(r.L, sr), _t60(r.R, sr)
        out.append((abs(tl - want) <= 0.03 * want and abs(tr - want) <= 0.03 * want,
                    f"comb {k} at {f} Hz, decay {dec}, tilt {tilt:+}, q {q}{' set first' if qfirst else ''}: rings {tl:.2f} s left, {tr:.2f} s right (want {want})"))
    return out


def coupling(patch):
    """Coupling matrix. Lossless: with equal ring times and no extra damping, the combs still decay in `decay` seconds at
    any coupling (a matrix with gain or loss would change that). It really couples: one long-ringing comb among short ones
    keeps its ring at 0 and hands energy to the others when coupled. It adds no stereo: spread 0 stays bit-identical."""
    out = []
    sr = 48000
    iso = ["exc-in 0", "body-in 0", "direct-in 1", "drive-in 0", "wash-in 0", "hp-in 50", "shift-in 0", "pitch-in 1",
           "level-in 0.3", "input-in 1", "damp-in 18000", "tilt-in 0"]

    def render(c, *msgs):
        r = P.render(patch, 4.0, sr, P.exciter("hat", sr), [_setup(3), P.msg(-0.1, *iso, *msgs, f"couple-in {c}"), P.hit(0.05)])
        return r.L

    for c in (0.0, 0.5, 1.0):
        t = _t60(render(c, "decay-in 3"), sr)
        out.append((abs(t - 3.0) <= 0.15, f"couple {c}: equal combs, decay 3 s: rings {t:.2f} s (want 3.0)"))
    lone = ["decay-in 1", "f0-in 200", "q0-in 4"] + [f"q{i}-in 0.1" for i in range(1, 12)]
    # coupled, the tail drops into numerical residue before the T60 fit window, so compare levels at 0.5 s instead
    x, y = render(0.0, *lone), render(1.0, *lone)
    a = _t60(x, sr)
    la, lb = (M.rms_db(v[int(0.5 * sr):int(0.75 * sr)]) for v in (x, y))
    out.append((abs(a - 4.0) <= 0.12 and lb < la - 40, f"one 4 s comb among 0.1 s combs: rings {a:.2f} s uncoupled; "
                f"level at 0.5 s {la:.0f} dB uncoupled, {lb:.0f} dB at couple 1"))
    for ty in (2, 3):
        r = P.render(patch, 3.0, sr, P.exciter(P.TYPE_EXCITER[ty], sr),
                     [_setup(ty), P.msg(-0.1, "spread-in 0", "couple-in 1"), P.hit(0.05), P.hit(0.4)])
        d = float(np.abs(r.L - r.R).max())
        out.append((d == 0.0 and M.peak_db(r.L) > -60, f"type {ty}, couple 1, spread 0: max|L-R| = {d:.3g}"))
    return out


def _band(x, sr, f, width=6.0):
    """Keep a narrow Gaussian band (sigma = width Hz) around f. No sharp edges, so a hit does not smear into the tail."""
    X = np.fft.rfft(x, 2 * len(x))
    X *= np.exp(-0.5 * ((np.fft.rfftfreq(2 * len(x), 1 / sr) - f) / width) ** 2)
    return np.fft.irfft(X)[:len(x)]


def ring_eq(patch):
    """Ring EQ inside the comb loops: at the peak the ring time is scaled by 2^gain, a distant partial is left alone, gain
    0 does nothing whatever the frequency and Q, sweeping the sliders while ringing stays bounded, and spread 0 stays mono."""
    out = []
    sr = 48000
    iso = ["exc-in 0", "body-in 0", "direct-in 1", "drive-in 0", "wash-in 0", "hp-in 50", "shift-in 0", "pitch-in 1",
           "level-in 0.3", "input-in 1", "damp-in 18000", "tilt-in 0", "decay-in 2"] + [f"f{i}-in 200" for i in range(12)]

    def render(*msgs):
        return P.render(patch, 4.0, sr, P.exciter("hat", sr), [_setup(3), P.msg(-0.1, *iso, *msgs), P.hit(0.05)]).L
    for g, f0, coupled in ((1, 200, 0), (-1, 200, 0), (1, 1000, 0), (1, 200, 1)):
        x = render(f"eqfreq-in {f0}", f"eqgain-in {g}", "eqq-in 8", f"couple-in {coupled}")
        other = 1000 if f0 == 200 else 200
        at, away = _t60(_band(x, sr, f0), sr), _t60(_band(x, sr, other), sr)
        want = 2.0 * 2 ** g
        out.append((abs(at - want) <= 0.08 * want and abs(away - 2.0) <= 0.1,
                    f"gain {g:+} at {f0} Hz, couple {coupled}: rings {at:.2f} s there (want {want}), {away:.2f} s at {other} Hz (want 2.0)"))
    a, b = render("eqgain-in 0", "eqfreq-in 200", "eqq-in 12"), render("eqgain-in 0", "eqfreq-in 9000", "eqq-in 0.3")
    out.append((bool((a == b).all()), "gain 0: identical output for any frequency and Q"))
    ev = [_setup(3), P.msg(-0.1, "couple-in 0.5", "decay-in 8"), P.hit(0.05), P.hit(1.0)]
    rng = np.random.default_rng(3)
    ev += [P.msg(0.1 + 0.02 * k, f"eqfreq-in {100 * 160 ** rng.random():.1f}", f"eqgain-in {rng.uniform(-4, 4):.2f}",
                 f"eqq-in {0.3 * 40 ** rng.random():.2f}") for k in range(150)]
    for rate in (44100, 192000):
        r = P.render(patch, 5.0, rate, P.exciter("crash", rate), ev)
        fin = bool(np.isfinite(r.L).all() and np.isfinite(r.R).all())
        tail = M.rms_db(r.L[int(4.5 * rate):])
        out.append((fin and -90 < tail < -3, f"random slider jumps every 20 ms at {rate} Hz: finite={fin}, level afterwards {tail:.1f} dB"))
    r = P.render(patch, 3.0, sr, P.exciter("crash", sr), [_setup(3), P.msg(-0.1, "spread-in 0", "eqgain-in 3", "eqfreq-in 400"), P.hit(0.05)])
    d = float(np.abs(r.L - r.R).max())
    out.append((d == 0.0, f"spread 0 with boost: max|L-R| = {d:.3g}"))
    return out


def mute_solo(patch):
    """Mute and solo gate comb output taps: all muted is silent, solo equals muting the other eleven, solo overrides mute,
    the single solos add up to the full sound, unmuting restores it exactly, and the clear buttons work."""
    sr = 48000
    base = ["body-in 0", "couple-in 0.5", "level-in 0.03"]

    def render(*msgs, later=()):
        ev = [_setup(3), P.msg(-0.15, *base, *msgs)] + ([P.msg(-0.05, *later)] if later else []) + [P.hit(0.05)]
        return P.render(patch, 1.5, sr, P.exciter("crash", sr), ev).L
    full = render()
    allm = [f"mute{i}-in 1" for i in range(12)]
    silent = float(np.abs(render(*allm)).max())
    others = render(*[f"mute{i}-in 1" for i in range(12) if i != 5])
    solo = render("solo5-in 1")
    over = render("mute5-in 1", "solo5-in 1")
    parts = sum(render(f"solo{i}-in 1") for i in range(12))
    err = M.rms_db(parts - full) - M.rms_db(full)
    back = render(*allm, "solo3-in 1", later=("mute-clear bang", "solo-clear bang"))
    return [(silent == 0.0 and M.peak_db(full) > -60, f"all muted: peak {silent:.3g}; unmuted {M.peak_db(full):.1f} dB"),
            (bool((solo == others).all() and (over == solo).all()) and M.peak_db(solo) > -60,
             f"solo 5 equals muting the other 11: {bool((solo == others).all())}; solo overrides mute: {bool((over == solo).all())}"),
            (err < -60, f"the 12 solos add up to the full sound: error {err:.0f} dB"),
            (bool((back == full).all()), f"unmute all and clear solo restore the sound exactly: {bool((back == full).all())}")]


def docs_current(patch):
    """Every CombCymbal*.pd named in the documents exists, and the documents name the patch in the repo."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    import glob, re
    text = "".join(open(f, encoding="utf-8").read() for f in glob.glob(os.path.join(root, "*.md")))
    named = set(re.findall(r"CombCymbal\w*\.pd", text))
    missing = sorted(n for n in named if not os.path.exists(os.path.join(root, n)))
    here = os.path.basename(patch)
    return [(not missing and here in named, f"docs name {sorted(named)}; missing files: {missing}; patch under test {here}")]


CHECKS = [docs_current, mono_at_zero, mono_after_rehit, width_present, factory_levels, preset_roundtrip, wash_curve, tuning_generator, decay_tilt, ring_multiplier, coupling, ring_eq, mute_solo, sample_rates, stability]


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
