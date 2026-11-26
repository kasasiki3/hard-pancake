"""2026-11-26 高側・低側を横に並べた配置（C45を2つのFETの間に渡す）の寄生を見積もり、前の縦並びと比べる。
寄生は「内層GNDの上0.21mmの表面の銅」として L ≈ μ0·h·(長さ/幅) で見積もった値（概算）:
  C45の経路 L45: 0805のESL約0.5nH ＋ パッド〜高側ドレイン1.5mm/幅2mm ＋ パッド〜低側ソース1.5mm/幅3mm ≈ 0.8nH（前は表面→ビア→裏面のSPベタ→ビアで3nH）
  高側ソース〜低側ドレイン lsw: 横3mm/幅5mm ≈ 0.2nH（前は縦に0.6nH）
  シャント〜GND lsh: シャント自身のESLを含めて ≈ 0.8nH（前は下端のGND帯まで1.5nH）。GND端はパッド内の4本のビアで内層へ
"""
from bridge_sim import run
from run_snub import snub

old = dict(ld=".9n", lsw=".6n", lsh="1.5n", lret=".5n", lgh="52n", lgl="40n")
new = dict(ld=".9n", lsw=".2n", lsh=".8n", lret=".5n", lgh="30n", lgl="30n")


def sn(l45):
    return snub("1", "4.7n").replace("L45 dh n45 3n", "L45 dh n45 %s" % l45)


for name, par, l45 in (("old", old, "3n"), ("new", new, ".8n"), ("new_x2", dict(new, lsw=".4n", lsh="1.6n", ld="1.8n", lret="1n"), "1.6n")):
    for idrv, d in (("18k", {}), ("75k", dict(isrc="60m", isnk="120m"))):
        for s in (1, -1):
            run("N_%s_%s_%s" % (name, idrv, "out" if s > 0 else "in"), sign=s, snub=sn(l45), **dict(par, **d))
