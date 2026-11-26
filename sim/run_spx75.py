"""2026-11-26 IDRIVE 75k(60/120mA)でSPxの負側に効くのはどの誘導分か。スナバ1Ω+4.7nF・C45あり、run_snub.py の寄生(nom)を基準に1つずつ半分にする。"""
from bridge_sim import run
from run_snub import new
fast = dict(isrc="60m", isnk="120m")


def sn(l45="3n", r="1", c="4.7n"):
    return ("L45 dh n45 %s Rpar=100\nC45 n45 sp 0.8u\nRsh1 dh s1 %s\nLsh1 s1 s1b 1n\nCsh1 s1b sw %s\nRsl1 dl s2 %s\nLsl1 s2 s2b 1n\nCsl1 s2b sp %s"
            % (l45, r, c, r, c))


for name, p in (("base", {}), ("lsh_half", dict(lsh=".75n")), ("lpg_half", dict(lpg="1.5n")), ("l45_1n", dict(snub=sn("1n"))),
                ("snub10n", dict(snub=sn(c="10n"))), ("nosnub", dict(snub="L45 dh n45 3n Rpar=100\nC45 n45 sp 0.8u"))):
    for s in (1, -1):
        k = dict(new, **fast)
        k.update(p)
        k.setdefault("snub", sn())
        run("P_%s_%s" % (name, "out" if s > 0 else "in"), sign=s, **k)
