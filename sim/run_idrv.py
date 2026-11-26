"""2026-11-26 IDRIVE 18k(30/60mA) と 75k(60/120mA) の比較。C45〜C47・スナバ(1Ω+4.7nF)あり、run_snub.py と同じ寄生。"""
from bridge_sim import run
from run_snub import snub, new, x2
for loop, par in (("nom", new), ("x2", x2)):
    for name, d in (("18k", {}), ("75k", dict(isrc="60m", isnk="120m"))):
        for s in (1, -1):
            run("I_%s_%s_%s" % (loop, name, "out" if s > 0 else "in"), sign=s, snub=snub("1", "4.7n"), **dict(par, **d))
