from dc import *
B=build('VBUS')
on=B['on']
tcu=[35,17.5,17.5,35]
print("x   widthF  widthIn1 widthIn2 widthB   area_um*mm (sum w*t) [mm2]")
res=[]
for x in np.arange(6,62,1.0):
    i=int((x-X0)/S)
    # y 40..60 の範囲のみ（パワー段）。複数区間の合計
    ws=[on[l][int((38-Y0)/S):int((62-Y0)/S),i].sum()*S for l in range(4)]
    a=sum(w*t for w,t in zip(ws,tcu))/1000
    res.append((x,ws,a))
    print("%4.0f"%x,"  ".join("%6.1f"%w for w in ws),"  %.3f mm2"%a)
