import fitz,sys
for f in sys.argv[1:]:
    d=fitz.open(f); out=open(f.replace('.pdf','.txt'),'w',encoding='utf-8')
    for i,p in enumerate(d): out.write(f"\n=====PAGE {i+1}=====\n"+p.get_text())
    print(f,len(d))
