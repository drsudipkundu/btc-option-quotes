#!/usr/bin/env python3
"""Merge files a recorder wrote in the wrong folder into the right one. Never overwrites, never deletes the source.
rootfix_merge.py SRC DST.  CSV in both places with the same header: rows of both, exact repeats once, in time order if the first
column is a number.  Anything else that exists in both and differs is saved beside it as NAME.rootcopy."""
import csv, os, shutil, sys
src, dst = sys.argv[1:3]
os.makedirs(dst, exist_ok=True)


def rows(p):
    with open(p, newline="") as f:
        return [r for r in csv.reader(f) if r]


for n in sorted(os.listdir(src)):
    a, b = os.path.join(src, n), os.path.join(dst, n)
    if not os.path.isfile(a):
        continue
    if not os.path.exists(b) or os.path.getsize(b) == 0:
        shutil.copy2(a, b); what = "copied"
    elif open(a, "rb").read() == open(b, "rb").read():
        what = "already the same"
    else:
        what = "differs, kept both (.rootcopy)"
        if n.endswith(".csv"):
            x, y = rows(b), rows(a)
            if x[:1] == y[:1]:
                body = list(dict.fromkeys(map(tuple, x[1:] + y[1:])))
                try:
                    body.sort(key=lambda r: float(r[0]))
                except ValueError:
                    pass
                shutil.copy2(b, b + ".before_merge")
                with open(b + ".tmp", "w", newline="") as f:
                    csv.writer(f, lineterminator="\n" if b"\r\n" not in open(b, "rb").read(4096) else "\r\n").writerows([x[0]] + body)
                os.replace(b + ".tmp", b)
                what = "merged %d + %d -> %d rows" % (len(x) - 1, len(y) - 1, len(body))
        if what.startswith("differs"):
            shutil.copy2(a, b + ".rootcopy")
    print("  %s/%s: %s" % (os.path.basename(dst), n, what))
