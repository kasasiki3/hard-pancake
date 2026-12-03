import re

t = open("review/r1203/work_power_stage/drv8323r.txt", encoding="utf-8").read()
t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t)
pages = re.split(r"=====PAGE (\d+)=====", t)
pdict = {int(pages[i]): pages[i + 1] for i in range(1, len(pages), 2)}

def dump(plist, outfn):
    with open(outfn, "w", encoding="utf-8") as f:
        for p in plist:
            f.write(f"\n================ PAGE {p} ================\n")
            f.write(pdict.get(p, ""))

dump([17, 18, 19], "review/r1203/work_gem_power_stage/drv_p17_19.txt")
dump([33, 35, 36, 37, 38, 39, 40, 41, 42], "review/r1203/work_gem_power_stage/drv_p33_42.txt")
dump([46, 47, 48, 49, 50, 51, 65, 66], "review/r1203/work_gem_power_stage/drv_p46_66.txt")
print("dumped clean")
