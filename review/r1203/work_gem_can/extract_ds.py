import fitz
import sys

sys.stdout.reconfigure(encoding='utf-8')

doc_iso = fitz.open(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\datasheet\ISO1044(絶縁CANトランシーバ).pdf")
with open(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\review\r1203\work_gem_can\ds_iso1044_extract.txt", "w", encoding="utf-8") as f:
    for p in [3, 4, 5, 6, 7, 8, 9, 10, 19, 20, 21, 22, 23]:
        if p < len(doc_iso):
            f.write(f"\n===== ISO1044 PAGE {p+1} =====\n")
            f.write(doc_iso[p].get_text())

doc_78 = fitz.open(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\datasheet\L78M05(CAN側5V).pdf")
with open(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\review\r1203\work_gem_can\ds_l78m05_extract.txt", "w", encoding="utf-8") as f:
    for p in [0, 2, 4, 5, 6, 7, 8, 25, 26, 27, 28, 29, 30]:
        if p < len(doc_78):
            f.write(f"\n===== L78M05 PAGE {p+1} =====\n")
            f.write(doc_78[p].get_text())
print("Extracted ISO1044 and L78M05.")
