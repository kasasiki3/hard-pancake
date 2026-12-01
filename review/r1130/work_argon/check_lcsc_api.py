import csv
import json
import os
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
JLC_DIR = os.path.join(ROOT, "review", "r1130", "jlc")
WORK_CACHE = os.path.join(ROOT, "review", "r1130", "work_argon", "eda_cache")
OLD_CACHE = os.path.join(ROOT, "tools", "build", "eda")
os.makedirs(WORK_CACHE, exist_ok=True)

lcscs = []
with open(os.path.join(JLC_DIR, "pancake_bom_jlc.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        lcscs.append((r["LCSC Part #"], r["Comment"], r["Footprint"], r["Designator"], "PCBA"))
with open(os.path.join(JLC_DIR, "pancake_bom_hand.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        lcscs.append((r["LCSC Part #"], r["Comment"], r["Footprint"], r["Designator"], "HAND"))

for lcsc, comment, fp, refs, mode in lcscs:
    cf = os.path.join(OLD_CACHE, lcsc + ".json")
    if not os.path.exists(cf):
        cf = os.path.join(WORK_CACHE, lcsc + ".json")
    if not os.path.exists(cf):
        try:
            u = f"https://easyeda.com/api/products/{lcsc}/components?version=6.4.19.5"
            data = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "curl/8.0"}), timeout=15).read()
            open(cf, "wb").write(data)
        except Exception as e:
            print(f"Failed EasyEDA {lcsc}: {e}")
            continue
    d = json.load(open(cf, encoding="utf-8")).get("result", {})
    title = d.get("title", "")
    pkg = d.get("packageDetail", {}).get("title", "")
    attrs = d.get("dataStr", {}).get("head", {}).get("c_para", {})
    val = attrs.get("Value", attrs.get("Resistance", attrs.get("Capacitance", "")))
    mpn = attrs.get("Manufacturer Part", "")
    jlc_class = attrs.get("JLCPCB Part Class", "")
    print(f"[{mode:<4}] {lcsc:<10} | BOM_val={comment:<14} | BOM_fp={fp[:28]:<28} | EDA_pkg={pkg[:28]:<28} | MPN={mpn:<22} | val={val:<10} | class={jlc_class}")
