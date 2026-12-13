"""Render a CombCymbal Pd patch headlessly and return its stereo output.

Needs numpy and vanilla Pd (the `pd` command, or set the PD environment variable to its path).
The patch is copied into a temp folder with its audio input/output swapped for test taps, so the
repo patch itself is never modified.
"""
import os, re, shutil, struct, subprocess, tempfile
from dataclasses import dataclass, field
import numpy as np

PD = os.environ.get("PD", "pd")


def wash_pos(gain):
    """Slider position (the `wash-in` value) that gives a wash loop gain; inverse of the patch's log mapping."""
    import math
    return 0.0 if gain <= 0 else math.log((1 - gain) / 0.2) / math.log(0.02)
T0 = 300  # ms from load until recording starts (setup messages use negative times)

TAP = ("#N canvas 0 0 200 200 12;\n#X obj 10 10 inlet~;\n#X obj 90 10 inlet~;\n"
       "#X obj 10 50 s~ ccL;\n#X obj 90 50 s~ ccR;\n#X connect 0 0 2 0;\n#X connect 1 0 3 0;\n")
SRC = ("#N canvas 0 0 200 200 12;\n#X obj 10 10 r~ ccin;\n#X obj 10 50 outlet~;\n#X obj 90 50 outlet~;\n"
       "#X connect 0 0 1 0;\n#X connect 0 0 2 0;\n")


# ---------- WAV I/O (PCM 16/24/32 and float32, mono or stereo) ----------
def write_wav(path, x, sr):
    x = np.asarray(x, dtype="<f4")
    data = x.tobytes()
    hdr = (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " +
           struct.pack("<IHHIIHH", 16, 3, 1, sr, sr * 4, 4, 32) + b"data" + struct.pack("<I", len(data)))
    with open(path, "wb") as f:
        f.write(hdr + data)


def read_wav(path):
    """Return (samples as float array shaped (n, channels), sample rate)."""
    d = open(path, "rb").read()
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(d):
        cid, size = d[pos:pos + 4], struct.unpack("<I", d[pos + 4:pos + 8])[0]
        body = d[pos + 8:pos + 8 + size]
        if cid == b"fmt ":
            tag, ch, sr, _, _, bits = struct.unpack("<HHIIHH", body[:16])
            if tag == 0xFFFE:
                tag = struct.unpack("<H", body[24:26])[0]
            fmt = (tag, ch, sr, bits)
        elif cid == b"data":
            data = body
        pos += 8 + size + (size & 1)
    tag, ch, sr, bits = fmt
    if tag == 3 and bits == 32:
        x = np.frombuffer(data, "<f4").astype(float)
    elif tag == 1 and bits == 16:
        x = np.frombuffer(data, "<i2") / 32768.0
    elif tag == 1 and bits == 24:
        b = np.frombuffer(data, np.uint8).reshape(-1, 3)
        x = ((b[:, 0].astype(np.int32) | b[:, 1].astype(np.int32) << 8 | b[:, 2].astype(np.int32) << 16) << 8 >> 8) / 8388608.0
    elif tag == 1 and bits == 32:
        x = np.frombuffer(data, "<i4") / 2147483648.0
    else:
        raise ValueError(f"unsupported WAV format {fmt}")
    n = len(x) // ch
    return x[:n * ch].reshape(n, ch), sr


# ---------- test excitations (stand-ins for the stick transient from a synth) ----------
def exciter(kind, sr, seed=1):
    """Short deterministic transients, peak 0.8. kind: hat | ride | crash."""
    rng = np.random.default_rng(seed)
    if kind == "hat":      # noise burst
        n = int(0.06 * sr); t = np.arange(n) / sr
        x = rng.standard_normal(n) * np.minimum(t / 0.001, 1) * np.exp(-t / 0.012)
    elif kind == "ride":   # bright pitch-swept sine tick
        n = int(0.03 * sr); t = np.arange(n) / sr
        f = 900 + 7100 * np.exp(-t / 0.001)
        x = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t / 0.004)
    elif kind == "crash":  # low saw thump
        n = int(0.2 * sr); t = np.arange(n) / sr
        f = 110 + 290 * np.exp(-t / 0.01)
        ph = np.cumsum(f) / sr
        x = (2 * (ph % 1) - 1) * np.exp(-t / 0.04)
    else:
        raise ValueError(kind)
    return 0.8 * x / np.abs(x).max()


TYPE_EXCITER = ["hat", "hat", "ride", "crash"]  # closed, open, ride, crash


def hit(t, vel=1.0):
    """Event: trigger the excitation at time t (seconds after recording start) with a gain."""
    return (t, [f"excgain {vel}", "exchit bang"])


def msg(t, *messages):
    """Event: send Pd messages (e.g. 'spread-in 0') at time t. Negative t = setup before recording."""
    return (t, list(messages))


@dataclass
class Render:
    L: np.ndarray
    R: np.ndarray
    sr: int
    log: str = ""
    probes: list = field(default_factory=list)  # (name, value) in the order Pd printed them
    dir: str = ""


def render(patch, dur, sr=48000, excitation=None, events=(), probes=(), keep_dir=False, timeout=600):
    """Render `dur` seconds. excitation: float array played into the plug-in by each hit() event."""
    src = open(patch).read()
    src, n1 = re.subn(r"(#X obj \d+ \d+ )dac~;", r"\1cc_tap;", src)
    src, n2 = re.subn(r"(#X obj \d+ \d+ )adc~ 1 2;", r"\1cc_src;", src)
    if n1 != 1 or n2 != 1:
        raise RuntimeError("patch must contain exactly one dac~ and one 'adc~ 1 2'")
    tmp = tempfile.mkdtemp(prefix="cc_")
    open(f"{tmp}/dut.pd", "w").write(src)
    open(f"{tmp}/cc_tap.pd", "w").write(TAP)
    open(f"{tmp}/cc_src.pd", "w").write(SRC)
    if excitation is None:
        excitation = np.zeros(8)
    write_wav(f"{tmp}/excite.wav", excitation, sr)

    N = int(round(dur * sr))
    o, c = [], []
    def add(t):
        o.append(f"#X {t};"); return len(o) - 1
    dut = add("obj 10 10 dut")
    lb = add("obj 100 10 loadbang")
    ex = add(f"obj 400 10 table exarr {len(excitation)}")
    rd = add("msg 100 40 read -resize excite.wav exarr"); sf = add("obj 100 60 soundfiler")
    dsp = add("msg 200 40 \\; pd dsp 1")
    c += [(lb, rd), (rd, sf), (lb, dsp)]
    play = add("obj 10 100 tabplay~ exarr"); gain = add("obj 10 130 *~ 1"); tin = add("obj 10 160 s~ ccin")
    c += [(play, gain), (gain, tin)]
    g = add("obj 100 100 r excgain"); c.append((g, gain, 1))
    h = add("obj 150 100 r exchit"); c.append((h, play))
    rl, rr = add("obj 300 100 r~ ccL"), add("obj 380 100 r~ ccR")
    tl, tr = add(f"obj 300 130 tabwrite~ recL"), add(f"obj 380 130 tabwrite~ recR")
    add(f"obj 300 160 table recL {N}"); add(f"obj 380 160 table recR {N}")
    c += [(rl, tl), (rr, tr)]
    start = add(f"obj 100 200 del {T0}"); c.append((lb, start)); c += [(start, tl), (start, tr)]
    for t, msgs in events:
        d = add(f"obj 100 230 del {int(round(T0 + t * 1000))}")
        m = add("msg 100 260 " + " ".join("\\; " + s for s in msgs))
        c += [(lb, d), (d, m)]
    for p in probes:
        c.append((add(f"obj 500 100 r {p}"), add(f"obj 500 130 print P_{p}")))
    end = add(f"obj 100 300 del {T0 + int(dur * 1000) + 30}")
    wr = add(f"msg 100 330 write -wave -bytes 4 -nframes {N} out.wav recL recR"); wsf = add("obj 100 360 soundfiler")
    q = add(f"obj 100 400 del {T0 + int(dur * 1000) + 80}"); qm = add("msg 100 430 \\; pd quit")
    c += [(lb, end), (end, wr), (wr, wsf), (lb, q), (q, qm)]
    with open(f"{tmp}/main.pd", "w") as f:
        f.write("#N canvas 0 0 600 500 12;\n" + "\n".join(o) + "\n")
        for a, b, *i in c:
            f.write(f"#X connect {a} 0 {b} {i[0] if i else 0};\n")
    p = subprocess.run([PD, "-nogui", "-batch", "-r", str(sr), "-path", tmp, f"{tmp}/main.pd"],
                       cwd=tmp, capture_output=True, text=True, timeout=timeout)
    log = p.stdout + p.stderr
    if not os.path.exists(f"{tmp}/out.wav"):
        raise RuntimeError("Pd produced no output:\n" + log[-2000:])
    x, _ = read_wav(f"{tmp}/out.wav")
    pr = [(m.group(1), float(m.group(2))) for m in re.finditer(r"P_([\w-]+): (-?[\d.e+-]+)", log)]
    res = Render(x[:, 0].copy(), x[:, 1].copy(), sr, log, pr, tmp)
    if not keep_dir:
        shutil.rmtree(tmp, ignore_errors=True); res.dir = ""
    return res
