"""Audio metrics for judging cymbal renders (numpy only)."""
import numpy as np

BANDS = [(200, 400), (400, 800), (800, 1600), (1600, 3200), (3200, 6400), (6400, 12800)]


def db(x):
    return 20 * np.log10(max(float(x), 1e-12))


def peak_db(x):
    return db(np.abs(x).max())


def rms_db(x):
    return db(np.sqrt(np.mean(np.square(x)))) if len(x) else -240.0


def _frames(x, n, hop):
    pad = np.concatenate([x, np.zeros(n)])
    idx = np.arange(0, max(len(x) - n, 0) + 1, hop)
    w = np.hanning(n)
    return np.stack([pad[i:i + n] * w for i in idx]), (idx + n / 2)


def centroid_at(x, sr, t, n=2048):
    """Spectral centroid (Hz) of the n-sample window starting at time t."""
    i = int(t * sr)
    seg = x[i:i + n]
    if len(seg) < n:
        return float("nan")
    mag = np.abs(np.fft.rfft(seg * np.hanning(n)))
    f = np.fft.rfftfreq(n, 1 / sr)
    m = f < 20000
    return float((mag[m] * f[m]).sum() / (mag[m].sum() + 1e-12))


def t60_bands(x, sr, t_start=0.0, bands=BANDS, n=2048, hop=512):
    """Decay time to -60 dB per band, extrapolated from the -5 to -25 dB span of the backward-integrated
    energy decay. None where the band does not decay 25 dB within the render or the estimate exceeds it."""
    fr, centres = _frames(x[int(t_start * sr):], n, hop)
    P = np.abs(np.fft.rfft(fr, axis=1)) ** 2
    f = np.fft.rfftfreq(n, 1 / sr)
    out = {}
    for lo, hi in bands:
        if hi > sr / 2:
            continue
        e = P[:, (f >= lo) & (f < hi)].sum(axis=1)
        k = int(np.argmax(e))
        edc = np.cumsum(e[k:][::-1])[::-1]
        d = 10 * np.log10(edc / edc[0] + 1e-30)
        i5, i25 = np.argmax(d <= -5), np.argmax(d <= -25)
        if d[-1] > -25 or i25 <= i5:
            out[(lo, hi)] = None
        else:
            t = 3 * (i25 - i5) * hop / sr
            out[(lo, hi)] = round(t, 2) if t <= len(fr) * hop / sr else None   # not extrapolated past the render
    return out


def stereo(L, R, sr, t0, t1):
    """(correlation, side/mid level in dB) over a time window. Mono = side/mid at or below about -100 dB."""
    s = slice(int(t0 * sr), int(t1 * sr))
    l, r = L[s], R[s]
    mid, side = (l + r) / 2, (l - r) / 2
    corr = float(np.corrcoef(l, r)[0, 1]) if l.std() > 0 and r.std() > 0 else 1.0
    return corr, rms_db(side) - rms_db(mid)


def swell(x, sr, hit_times, win=0.06):
    """Peak short-time RMS (20 ms) in the `win` seconds after each hit, in dB relative to the first hit."""
    n, hop = int(0.02 * sr), int(0.005 * sr)
    peaks = []
    for t in hit_times:
        seg = x[int(t * sr):int((t + win) * sr)]
        rm = [np.sqrt(np.mean(seg[i:i + n] ** 2)) for i in range(0, max(len(seg) - n, 1), hop)]
        peaks.append(max(rm))
    return [round(db(p) - db(peaks[0]), 1) for p in peaks]


def summary(L, R, sr, hit_t=0.0, times=(0.1, 0.25, 0.5, 1.0, 2.0)):
    """Compact single-hit description used by the report and the reference comparison."""
    m = (L + R) / 2
    c = {t: round(centroid_at(m, sr, hit_t + t)) for t in times if (hit_t + t + 0.05) * sr < len(m)}
    corr, sm = stereo(L, R, sr, hit_t + 0.1, min(hit_t + 1.0, len(L) / sr))
    return {"peak_db": round(peak_db(np.stack([L, R])), 1), "rms_first_s_db": round(rms_db(m[int(hit_t * sr):int((hit_t + 1) * sr)]), 1),
            "t60": t60_bands(m, sr, hit_t), "centroid_hz": c, "stereo_corr": round(corr, 3), "side_mid_db": round(sm, 1)}
