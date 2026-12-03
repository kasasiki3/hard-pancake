import fitz,sys,os
src="C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/datasheet/"
for f in os.listdir(src):
    if f.endswith(".pdf"):
        d=fitz.open(src+f)
        out=open("txt_"+str(abs(hash(f))%10000)+"_"+f[:12].encode('ascii','ignore').decode()+".txt","w",encoding="utf-8")
        for i,p in enumerate(d):
            out.write(f"\n=====PAGE {i+1}=====\n"+p.get_text())
        print(f,len(d))
