import csv
import os
import subprocess
import zipfile
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
K = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
JLC_ZIP = os.path.join(ROOT, "kicad", "production", "pancake_gerber.zip")
TMP_GBR = os.path.join(ROOT, "review", "r1130", "work_argon", "tmp_gerber")

for fn in ['pancake_bom_hand.csv', 'pancake_bom_jlc.csv', 'pancake_cpl_jlc.csv', '発注メモ.md']:
    b1 = open(os.path.join(ROOT, "review", "r1130", "jlc", fn), "rb").read()
    b2 = open(os.path.join(ROOT, "kicad", "production", fn), "rb").read()
    print(f"Sync r1130/jlc vs kicad/production [{fn}]: {b1 == b2}")

os.makedirs(TMP_GBR, exist_ok=True)
for f in os.listdir(TMP_GBR):
    os.remove(os.path.join(TMP_GBR, f))

layers = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
subprocess.run([K, "pcb", "export", "gerbers", "--check-zones", "--subtract-soldermask", "-l", layers, "-o", TMP_GBR, PCB], check=True, capture_output=True)
subprocess.run([K, "pcb", "export", "drill", "--format", "excellon", "--drill-origin", "absolute", "--excellon-units", "mm",
                "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2", "-o", TMP_GBR + os.sep, PCB], check=True, capture_output=True)

def strip_date(text):
    # Strip TF.CreationDate or similar header timestamps
    lines = []
    for l in text.splitlines():
        if "CreationDate" in l or "Creation" in l or "DRILL file" in l:
            continue
        lines.append(l)
    return "\n".join(lines)

with zipfile.ZipFile(JLC_ZIP, "r") as z:
    zfiles = set(z.namelist())
    tfiles = set(os.listdir(TMP_GBR))
    print("Gerber file list match:", zfiles == tfiles, f"({len(zfiles)} files)")
    diffs = []
    for fn in sorted(zfiles & tfiles):
        ztxt = strip_date(z.read(fn).decode("utf-8", errors="replace"))
        ttxt = strip_date(open(os.path.join(TMP_GBR, fn), encoding="utf-8", errors="replace").read())
        if ztxt != ttxt:
            diffs.append(fn)
    print("Gerber contents diff (excluding timestamps):", diffs)
