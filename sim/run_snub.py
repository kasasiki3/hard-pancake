"""2026-11-26 各FETのD-SにRCスナバ（部品の誘導分1nH込み）を付けたときのVDSの跳ねとSPxの負側。C45〜C47あり、run_review.py と同じ寄生。"""
from bridge_sim import run
new = dict(ld=".9n", lsw=".6n", lsh="1.5n", lret=".5n", lgh="52n", lgl="40n")
x2 = dict(ld="1.8n", lsw="1.2n", lsh="3n", lret="1n", lgh="52n", lgl="40n")
c45 = "L45 dh n45 3n Rpar=100\nC45 n45 sp 0.8u"


def snub(r, c):
    return (c45 + "\nRsh1 dh s1 %s\nLsh1 s1 s1b 1n\nCsh1 s1b sw %s\nRsl1 dl s2 %s\nLsl1 s2 s2b 1n\nCsl1 s2b sp %s" % (r, c, r, c))


if __name__ == "__main__":
  for loop, par in (("nom", new), ("x2", x2)):
      for name, sn in (("none", c45), ("2.2R_2.2n", snub("2.2", "2.2n")), ("1.5R_3.3n", snub("1.5", "3.3n")),
                       ("2.2R_4.7n", snub("2.2", "4.7n")), ("1R_4.7n", snub("1", "4.7n"))):
          for s in (1, -1):
              run("S_%s_%s_%s" % (loop, name, "out" if s > 0 else "in"), sign=s, snub=sn, **par)
