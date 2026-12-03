import fitz,sys
d=fitz.open("C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/datasheet/drv8323r.pdf")
p=d[17]
for w in p.get_text("words"):
    if w[4] in ("1200","1700","595","700","805","0.747","0.765","0.782","900","MIN","TYP","MAX","96%","170","28"): print(w[4],round(w[0]),round(w[1]))
