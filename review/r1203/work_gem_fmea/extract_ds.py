import fitz
from pathlib import Path
import re

ds_dir = Path(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\datasheet")

def search_pdf(filename, patterns, max_hits=8):
    p = ds_dir / filename
    doc = fitz.open(p)
    print(f"\n================ {filename} ({len(doc)} pages) ================")
    for pat in patterns:
        hits = []
        rx = re.compile(pat, re.IGNORECASE)
        for i, page in enumerate(doc, 1):
            txt = page.get_text("text")
            for m in rx.finditer(txt):
                start = max(0, m.start() - 120)
                end = min(len(txt), m.end() + 200)
                snip = txt[start:end].replace("\n", " ")
                hits.append((i, snip))
                if len(hits) >= max_hits:
                    break
            if len(hits) >= max_hits:
                break
        print(f"--- Pattern: {pat} ({len(hits)} hits) ---")
        for pg, snip in hits:
            print(f"  p.{pg}: {snip}")

search_pdf("drv8323r.pdf", [
    r"Absolute Maximum Ratings",
    r"6x PWM",
    r"shoot-through|handshaking|dead time",
    r"VDS.*overcurrent|tOCP",
    r"Buck Regulator.*Current|ILIM|thermal shutdown",
    r"ESD Ratings",
], max_hits=3)

search_pdf("ISO1044(絶縁CANトランシーバ).pdf", [
    r"ESD Ratings|IEC 61000",
    r"Powered Off|Unpowered|VCC1.*0|Table 8-1",
    r"Bus.*Fault|CANH.*CANL.*-58|-70",
], max_hits=3)

search_pdf("C145537(MOSFET).pdf", [
    r"Pulsed Drain Current|IDM|EAS|Avalanche",
    r"Safe Operating Area",
], max_hits=3)

search_pdf("L78M05(CAN側5V).pdf", [
    r"Absolute Maximum|Short circuit|Thermal",
], max_hits=2)

search_pdf("SN74LVC1G17DBVR_UMW(C7394021).pdf", [
    r"Absolute Maximum|Ioff|5\.5",
], max_hits=2)
