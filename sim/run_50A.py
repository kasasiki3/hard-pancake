"""2026-11-28 横並びの配置（run_sidebyside.py と同じ寄生、IDRIVE 75kΩ、スナバ1Ω+4.7nF）で、相電流30A→50AにしたときのVDSの跳ね・SPxの負側・ゲートの浮き。
SPx/SNxの絶対最大は連続±1V、200ns過渡±3V。SHxの過渡は-7V（DRV8323Rデータシート7.1）。"""
from bridge_sim import run
from run_snub import snub

# run_sidebyside.py と同じ値（あちらは import すると全部走るので写した）
new = dict(ld=".9n", lsw=".2n", lsh=".8n", lret=".5n", lgh="30n", lgl="30n")


def sn(l45):
    return snub("1", "4.7n").replace("L45 dh n45 3n", "L45 dh n45 %s" % l45)

if __name__ == "__main__":
    k75 = dict(isrc="60m", isnk="120m")
    for name, par, l45 in (("new", new, ".8n"), ("new_x2", dict(new, lsw=".4n", lsh="1.6n", ld="1.8n", lret="1n"), "1.6n")):
        for il in (30, 50):
            for s in (1, -1):
                run("A50_%s_%dA_%s" % (name, il, "out" if s > 0 else "in"), sign=s, snub=sn(l45), il=il, **dict(par, **k75))
