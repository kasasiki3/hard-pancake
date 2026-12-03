exec(open("ext.py",encoding="utf-8").read())
# 0) 再現: 停止30A 150℃到達
t,T,y,t150,hot=run("stall",30); print("stall30 t150=%.1f %s"%(t150,hot))
# 1) 735 15.1A 連続（1800s時点）のD依存
print("735 i=15.1 20kHz 1800s 各D: 最熱FET温度（FET別）")
for D in (0.07,0.2,0.35,0.5,0.65,0.8,1.0):
    t,T,sc=M.sim("d735_15.1_%g"%D,15.1)
    print(" D=%.2f "%D+" ".join("%s%.0f"%(q,T[-1,j]) for j,q in enumerate(FETS) if q in sc["fet"]), " max=%.0f"%T[-1,:7].max())
print("735 i=30 3s 各D:")
for D in (0.15,0.3,0.5,0.7,0.85,1.0):
    t,T,sc=M.sim("d735_30_%g"%D,30)
    y=T[:,:7].max(axis=1); k=int(np.argmax(y>=150)); t150=t[k] if y[k]>=150 else float('inf')
    print(" D=%.2f 3s: "%D+" ".join("%s%.0f"%(q,np.interp(3,t,T[:,j])) for j,q in enumerate(FETS) if q in sc["fet"]), " t150=%.1f"%t150)
