#!/usr/bin/env python3
"""CombCymbal measurement harness.

  python harness/run.py tests [name ...]        regression checks (exit code 1 on failure)
  python harness/run.py report [--json FILE]    metrics for the four factory types
  python harness/run.py compare REF.wav --type N [--tilt T]
                                                 the same metrics for a reference recording next to the patch

Options: --patch FILE (default: the highest-versioned CombCymbal*.pd in the repo root), --sr RATE.
"""
import argparse, glob, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import checks, metrics as M, pdrender as P


def default_patch():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    found = sorted(glob.glob(os.path.join(root, "CombCymbal*.pd")))
    if not found:
        sys.exit("no CombCymbal*.pd found; pass --patch")
    return found[-1]


def cmd_tests(a):
    names = {f.__name__: f for f in checks.CHECKS}
    chosen = [names[n] for n in a.names] if a.names else checks.CHECKS
    bad = 0
    for f in chosen:
        t = time.time()
        try:
            res = f(a.patch)
        except Exception as e:  # a crashed check is a failed check
            res = [(False, f"error: {e}")]
        for ok, d in res:
            bad += not ok
            print(f"{'PASS' if ok else 'FAIL'}  {f.__name__}: {d}")
        print(f"      ({time.time() - t:.1f} s)")
    print("\nAll checks passed." if not bad else f"\n{bad} check(s) FAILED.")
    return 1 if bad else 0


def cmd_report(a):
    rows = checks.report(a.patch, a.sr)
    for name, s in rows.items():
        print(f"\n== {name} ==")
        for k, v in s.items():
            print(f"  {k}: {v}")
    if a.json:
        json.dump(rows, open(a.json, "w"), indent=1)
    return 0


def cmd_compare(a):
    x, sr = P.read_wav(a.ref)
    L, R = x[:, 0], x[:, -1]
    m = np.abs(x).max(axis=1)
    t0 = max(int(np.argmax(m > m.max() * 0.01)) / sr - 0.005, 0)   # onset: first sample above -40 dB of peak
    dur = len(L) / sr - t0
    ref = M.summary(L, R, sr, t0)
    r = P.render(a.patch, min(dur, 12.0), sr, P.exciter(P.TYPE_EXCITER[a.type], sr), [checks._setup(a.type, *([f"tilt-in {a.tilt}"] if a.tilt is not None else [])), P.hit(0.0)])
    out = M.summary(r.L, r.R, sr, 0.0)
    print(f"reference onset {t0:.3f} s, length {dur:.1f} s, {sr} Hz{' (mono file)' if x.shape[1] == 1 else ''}")
    for k in ref:
        print(f"{k}:\n   ref  {checks._plain(ref[k])}\n   patch {checks._plain(out[k])}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--patch", default=None); ap.add_argument("--sr", type=int, default=48000)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tests"); t.add_argument("names", nargs="*")
    r = sub.add_parser("report"); r.add_argument("--json")
    c = sub.add_parser("compare"); c.add_argument("ref"); c.add_argument("--type", type=int, required=True, choices=range(4))
    c.add_argument("--tilt", type=float, default=None, help="override the preset's decay tilt for the patch render")
    a = ap.parse_args()
    a.patch = os.path.abspath(a.patch or default_patch())
    sys.exit({"tests": cmd_tests, "report": cmd_report, "compare": cmd_compare}[a.cmd](a))


if __name__ == "__main__":
    main()
