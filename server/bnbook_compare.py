#!/usr/bin/env python3
"""Does Binance lead Delta? Reads fast_*.jsonl(.gz) written by bnbook_recorder.py.  Usage: bnbook_compare.py FOLDER   (needs numpy)
1 lead: correlation of 200 ms mid changes, Binance shifted 0..3 s before / after Delta.
2 jumps: Binance moves >= X % within 1 s -> how often and how late Delta follows; the same count started from Delta (mirror check).
3 book imbalance (Binance top 20) vs the later Delta move, 1 s to 5 min, judged on whole days, not lines."""
import glob, gzip, json, os, sys
import numpy as np
S = 5                                                       # lines per second


def load(folder):
    R = []
    for p in sorted(glob.glob(os.path.join(folder, "fast_*.jsonl*"))):
        if p.endswith(".part"):
            continue
        for s in (gzip.open(p, "rt") if p.endswith(".gz") else open(p)):
            try:
                x = json.loads(s)
            except ValueError:
                continue
            if isinstance(x, list) and x[1] is not None and x[11] is not None:
                R.append((x[0], (x[1] + x[2]) / 2, (x[11] + x[12]) / 2, x[5], x[6]))
    a = np.array(sorted(R), float)
    k = np.round((a[:, 0] - a[0, 0]) / 200).astype(int)     # even 200 ms grid, holes stay NaN
    g = np.full((k[-1] + 1, 4), np.nan)
    g[k] = a[:, 1:]
    return a[0, 0], g


def corr(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    return np.corrcoef(x[m], y[m])[0, 1] if m.sum() > 100 else np.nan


def jumps(a, b, pct, wait=5 * S):
    """a leads? each jump of a >= pct in 1 s; b followed = at least half that size the same way, from the same start"""
    ra = a[S:] / a[:-S] - 1
    n, late = 0, []
    hit = np.where(np.abs(ra) >= pct / 100)[0]
    last = -10 ** 9
    for h in hit:
        if h - last < 10 * S or h + S + wait >= len(b):
            continue
        last = h; n += 1
        sg, need = np.sign(ra[h]), abs(ra[h]) / 2
        path = sg * (b[h:h + S + wait] / b[h] - 1)
        ok = np.where(path >= need)[0]
        own = np.where(sg * (a[h:h + S + 1] / a[h] - 1) >= need)[0]
        if len(ok) and len(own):
            late.append((ok[0] - own[0]) / S)
    return n, np.array(late)


def main():
    t0, g = load(sys.argv[1])
    b, d = g[:, 0], g[:, 1]
    print("hours %.1f, both present %.1f %%" % (len(g) / S / 3600, 100 * np.isfinite(b + d).mean()))
    rb, rd = np.diff(np.log(b)), np.diff(np.log(d))
    print("\n1 LEAD  shift (s, + = Binance first)  correlation")
    c = {k: corr(rb[max(0, -k):len(rb) - max(0, k)], rd[max(0, k):len(rd) - max(0, -k)]) for k in range(-15, 16)}
    for k in range(-15, 16):
        print("  %+.1f  %+.3f" % (k / S, c[k]))
    print("  best shift %+.1f s" % (max(c, key=lambda k: np.nan_to_num(c[k], nan=-9)) / S))
    print("\n2 JUMPS in 1 s     count  followed within 5 s   median delay s   delay > 0.5 s")
    for pct in (0.03, 0.05, 0.1, 0.2):
        for nm, x, y in (("Binance->Delta", b, d), ("Delta->Binance", d, b)):
            n, l = jumps(x, y, pct)
            print("  %.2f %% %s %5d  %s" % (pct, nm, n, "-" if not n else "%.0f %%   %s" % (100 * len(l) / n, "-" if not len(l) else "%+.1f   %.0f %%" % (np.median(l), 100 * (l > .5).mean()))))
    print("\n3 IMBALANCE (Binance top 20) vs later Delta move: mean daily correlation, t over days")
    im = (g[:, 2] - g[:, 3]) / (g[:, 2] + g[:, 3])
    day = ((t0 / 1000 + np.arange(len(g)) / S + 19800) // 86400).astype(int)
    for sec in (1, 5, 30, 60, 300):
        f = np.full(len(g), np.nan); h = sec * S
        f[:-h] = d[h:] / d[:-h] - 1
        q = np.array([corr(im[day == z], f[day == z]) for z in np.unique(day)]); q = q[np.isfinite(q)]
        print("  %4d s  %s  days %d" % (sec, "-" if not len(q) else "%+.3f" % q.mean() + ("" if len(q) < 3 else "  t %+.1f" % (q.mean() / (q.std(ddof=1) / len(q) ** .5))), len(q)))


if __name__ == "__main__":
    main()
