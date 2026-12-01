import csv
import json
import os
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
JLC_DIR = os.path.join(ROOT, "review", "r1130", "jlc")
WORK_CACHE = os.path.join(ROOT, "review", "r1130", "work_argon", "jlc_api_cache")
os.makedirs(WORK_CACHE, exist_ok=True)

def get_jlc_info(lcsc):
    cf = os.path.join(WORK_CACHE, lcsc + ".json")
    if not os.path.exists(cf):
        u = f"https://cart.jlcpcb.com/shoppingCart/smtGood/getComponentDetail?componentCode={lcsc}"
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        data = urllib.request.urlopen(req, timeout=15).read()
        open(cf, "wb").write(data)
    return json.load(open(cf, encoding="utf-8")).get("data", {})

pcba_rows = []
with open(os.path.join(JLC_DIR, "pancake_bom_jlc.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        refs = r["Designator"].split(",")
        pcba_rows.append((r["LCSC Part #"], r["Comment"], r["Footprint"], len(refs), r["Designator"]))

counts = {"Basic": 0, "Preferred": 0, "Extended": 0}
ext_list = []
pref_list = []
basic_list = []
total_part_cost_1board = 0.0

print("=== JLCPCB PCBA 44種のリアルタイム区分・在庫・単価検証 ===")
for lcsc, comment, fp, qty, refs in pcba_rows:
    info = get_jlc_info(lcsc)
    if not info:
        print(f"  [ERROR] {lcsc}: API data empty")
        continue
    btype = info.get("componentLibraryType", "")
    pref = info.get("preferredComponentFlag", False)
    stock = info.get("stockCount", 0)
    mpn = info.get("componentModelEn", "")
    brand = info.get("componentBrandEn", "")
    prices = info.get("prices", [])
    unit_price = prices[0].get("productPrice", 0.0) if prices else 0.0
    if btype == "base":
        cat = "Basic"
        basic_list.append((lcsc, mpn, qty))
    elif pref:
        cat = "Preferred"
        pref_list.append((lcsc, mpn, qty))
    else:
        cat = "Extended"
        ext_list.append((lcsc, mpn, qty, stock, unit_price, refs))
    counts[cat] += 1
    total_part_cost_1board += unit_price * qty
    flag_warn = " [LOW STOCK!]" if stock < qty * 5 else ""
    print(f"  {lcsc:<10} | {cat:<9} | qty={qty:2d} | stock={stock:8d} | ${unit_price:7.4f} | {brand:<16} | {mpn:<24} | {comment}{flag_warn}")

print("\n--- 集計 ---")
print(f"PCBA合計行数: {len(pcba_rows)}種 / {sum(r[3] for r in pcba_rows)}個")
print(f"  Basic     (取付費$0): {counts['Basic']}種")
print(f"  Preferred (取付費$0): {counts['Preferred']}種 -> {[x[0]+':'+x[1] for x in pref_list]}")
print(f"  Extended  (取付費$3): {counts['Extended']}種 (取付費合計: ${counts['Extended']*3})")
for lcsc, mpn, qty, stock, up, refs in ext_list:
    print(f"    - {lcsc:<10} {mpn:<24} (qty={qty}, stock={stock}, ${up:.4f}/個): {refs}")
print(f"1枚あたり部品代合計(参考・最安ティア前): ${total_part_cost_1board:.2f}")
