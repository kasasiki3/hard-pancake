"""LTspiceの.raw（過渡解析、バイナリ）を読んで、指定の電圧を図にする。使い方: python rawplot.py file.raw out.png "V(a)-V(b)" ... [--t 2.9e-6 3.3e-6]"""
import re, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def read(fn):
    b = open(fn, "rb").read()
    k = b.find("Binary:\n".encode("utf-16-le"))
    h = b[:k].decode("utf-16-le")
    nv = int(re.search(r"No. Variables:\s*(\d+)", h).group(1)); npt = int(re.search(r"No. Points:\s*(\d+)", h).group(1))
    names = re.findall(r"^\s*\d+\s+(\S+)\s+\S+\s*$", h.split("\nVariables:")[1], re.M)[:nv]
    dbl = "double" in h.split("Flags:")[1].split("\n")[0]
    d = b[k + len("Binary:\n".encode("utf-16-le")):]
    if dbl:
        a = np.frombuffer(d, dtype="<f8", count=npt * nv).reshape(npt, nv)
    else:
        rec = np.dtype([("t", "<f8")] + [("v%d" % i, "<f4") for i in range(1, nv)])
        r = np.frombuffer(d, dtype=rec, count=npt)
        a = np.column_stack([np.abs(r["t"])] + [r["v%d" % i].astype(float) for i in range(1, nv)])
    return {n.lower(): a[:, i] for i, n in enumerate(names)}


if __name__ == "__main__":
    args = sys.argv[1:]
    tw = None
    if "--t" in args:
        i = args.index("--t"); tw = (float(args[i + 1]), float(args[i + 2])); args = args[:i] + args[i + 3:]
    D = read(args[0])
    t = np.abs(D["time"])
    fig, ax = plt.subplots(figsize=(11, 5))
    for ex in args[2:]:
        terms = re.findall(r"([+-]?)\s*(V\([^)]+\))", ex)
        y = sum((-1 if s == "-" else 1) * D[v.lower()] for s, v in terms)
        ax.plot(t * 1e6, y, label=ex, lw=1)
    if tw:
        ax.set_xlim(tw[0] * 1e6, tw[1] * 1e6)
    ax.set_xlabel("µs"); ax.grid(lw=.3); ax.legend(fontsize=8)
    plt.tight_layout(); plt.savefig(args[1], dpi=110)
