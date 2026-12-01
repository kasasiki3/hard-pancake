#!/usr/bin/env bash
# 査読r1130の入力一式（今の作業ツリーの版）を review/r1130/ へ出す。プロジェクトルートで実行。
set -u
K="/c/Program Files/KiCad/10.0/bin/kicad-cli.exe"
D=review/r1130; mkdir -p $D/img
"$K" sch export netlist kicad/pancake.kicad_sch --format kicadxml -o $D/pancake.xml >/dev/null
python review/make_compact.py $D/pancake.xml $D/netlist.txt
"$K" pcb export pos kicad/pancake.kicad_pcb --format csv --units mm --side both -o $D/pos.csv >/dev/null
"$K" pcb drc kicad/pancake.kicad_pcb --schematic-parity --severity-all -o $D/drc.rpt >/dev/null
"$K" sch erc kicad/pancake.kicad_sch --severity-all -o $D/erc.rpt >/dev/null
"$K" sch export pdf kicad/pancake.kicad_sch -o $D/img/sch.pdf >/dev/null
for l in F.Cu In1.Cu In2.Cu B.Cu F.Fab; do
  ex="$l,Edge.Cuts"; [ $l = F.Cu ] && ex="F.Cu,F.Mask,F.SilkS,Edge.Cuts"; [ $l = F.Fab ] && ex="F.Fab,F.SilkS,Edge.Cuts"
  "$K" pcb export pdf kicad/pancake.kicad_pcb -o $D/img/$l.pdf -l "$ex" --mode-single >/dev/null
done
python - <<'EOF'
import fitz, glob, os
D="review/r1130/img"
for p in glob.glob(D+"/*.Cu.pdf")+[D+"/F.Fab.pdf"]:
    pg=fitz.open(p)[0]; pg.get_pixmap(dpi=400).save(p[:-4]+".png")
for i,pg in enumerate(fitz.open(D+"/sch.pdf")):
    pg.get_pixmap(dpi=150).save(f"{D}/sch_{i+1}.png")
EOF
mkdir -p $D/jlc; cp kicad/production/*.csv kicad/production/発注メモ.md $D/jlc/
git rev-parse --short HEAD > $D/base_commit.txt; git status --short >> $D/base_commit.txt
ls -la $D $D/img
