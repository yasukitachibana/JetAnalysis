#!/usr/bin/env python3
"""
(Lambda+AntiLambda)/2K0S and merged centralities from the V0InJet output.

  python3 V0InJet.py <output dir> <dir 1>:<weight 1> [<dir 2>:<weight 2> ...]

e.g. 0-10% from 0-5% and 5-10% with T_AA weights (26.0 and 20.4 /mb):
  python3 V0InJet.py V0_0010 V0_0005:26.0 V0_0510:20.4

The inputs are the count_* files (cross section weighted numbers of V0s and jets), so jets and V0s
are summed over the centralities with the same weights before the division.
Output (x_center x_low x_high value error):
  v0injet_*  K0S, Lambda, AntiLambda per jet (pt: also per area pi*R^2), same as in the C++ code
  ratio_*    (Lambda+AntiLambda)/2K0S. Negative yields after the hole subtraction are kept,
             so the ratio can be negative. "nan" only if the K0S yield is 0.
"""
import glob
import math
import os
import re
import sys


def read(path):
    with open(path) as f:
        rows = [[float(x) for x in l.split()] for l in f if l.strip() and not l.startswith("#")]
    return rows


def write(path, rows):
    with open(path, "w") as f:
        f.write("# x_center x_low x_high value error\n")
        for r in rows:
            f.write(" ".join(repr(x) for x in r) + "\n")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    out = sys.argv[1]
    inputs = []
    for a in sys.argv[2:]:
        d, _, w = a.rpartition(":")
        inputs.append((d, float(w)) if d else (a, 1.0))
    os.makedirs(out, exist_ok=True)

    k0s_files = sorted(glob.glob(os.path.join(inputs[0][0], "count_*V0InJet*_K0S.txt")))
    if not k0s_files:
        sys.exit("ERROR: no count_*V0InJet*_K0S.txt in " + inputs[0][0])

    for path in k0s_files:
        base = os.path.basename(path)[len("count_"):-len("_K0S.txt")]
        is_pt = "V0InJet_pt_" in base
        area = math.pi * float(re.search(r"jetr([0-9.]+)_", base).group(1)) ** 2 if is_pt else 1.0
        total = {}
        for s in ("K0S", "Lambda", "AntiLambda"):
            data = [(read(os.path.join(d, "count_%s_%s.txt" % (base, s))), w) for d, w in inputs]
            n_jet = sum(w * rows[0][5] for rows, w in data)
            merged = []
            for bins in zip(*[rows for rows, _ in data]):
                if len({tuple(b[1:3]) for b in bins}) != 1:
                    sys.exit("ERROR: different bins in " + base)
                val = sum(w * b[3] for b, (_, w) in zip(bins, data))
                err = math.sqrt(sum((w * b[4]) ** 2 for b, (_, w) in zip(bins, data)))
                merged.append((bins[0][0], bins[0][1], bins[0][2], val, err))
            total[s] = merged
            if n_jet > 0:
                write(os.path.join(out, "v0injet_%s_%s.txt" % (base, s)),
                      [(c, l, h, v / n_jet / area / (h - l), e / n_jet / area / (h - l)) for c, l, h, v, e in merged])
        ratio = []
        for k, a, b in zip(total["K0S"], total["Lambda"], total["AntiLambda"]):
            num, den = a[3] + b[3], 2 * k[3]
            if den != 0:
                r = num / den
                err = math.sqrt(a[4] ** 2 + b[4] ** 2 + (2 * r * k[4]) ** 2) / abs(den)
            else:
                r = err = float("nan")
            ratio.append((k[0], k[1], k[2], r, err))
        write(os.path.join(out, "ratio_%s.txt" % base), ratio)
    print("%d ratios written to %s" % (len(k0s_files), out))


if __name__ == "__main__":
    main()
