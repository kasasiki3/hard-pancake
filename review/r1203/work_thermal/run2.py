import sys
exec(open("ext.py",encoding="utf-8").read())
import time
def tmax(key,I,tt=1800):
    t,T,sc=M.sim(key,I); return T[:,:7].max(axis=1)[-1]
def cont(keyf, lim=125.0, lo=3, hi=40):
    for _ in range(9):
        mid=(lo+hi)/2
        if tmax(keyf(mid),mid)<lim: lo=mid
        else: hi=mid
    return lo
print("== 735 連続（1800秒後に最熱FET 125℃）の電流、D別 (20kHz, 内層0.5oz, 放熱なし)",flush=True)
for D in (0.3,0.5,0.7,0.8,0.9,0.95):
    I=cont(lambda i,D=D:"d735_%g_%g"%(i,D))
    print(" D=%.2f 連続 %.1fA"%(D,I),flush=True)
print("== 735 30A 150℃到達秒、D別",flush=True)
for D in (0.6,0.7,0.75,0.8,0.85,0.9,0.95):
    t,T,sc=M.sim("d735_30_%g"%D,30); y=T[:,:7].max(axis=1); k=int(np.argmax(y>=150))
    print(" D=%.2f t150=%.1f s, 3秒時 %.0f℃"%(D, t[k] if y[k]>=150 else 9999, np.interp(3,t,y)),flush=True)
print("== 735 25A/20A 150℃到達秒 D=0.85",flush=True)
for I in (20,25):
  for D in (0.7,0.85):
    t,T,sc=M.sim("d735_%g_%g"%(I,D),I); y=T[:,:7].max(axis=1); k=int(np.argmax(y>=150))
    print(" I=%g D=%.2f t150=%.1f 1800s=%.0f"%(I,D,t[k] if y[k]>=150 else 9999,y[-1]),flush=True)
print("== 40kHz",flush=True)
T5.FSW=40e3
for name,kf in (("stall",lambda i:"stall"),("rot50",lambda i:"rot50")):
    I=cont(kf); print(" %s 連続 %.1fA @40kHz"%(name,I),flush=True)
I=cont(lambda i:"d735_%g_0.8"%i); print(" 735 D=0.8 連続 %.1fA @40kHz"%I,flush=True)
for key,I0 in (("stall",30),("d735_30_0.8",30)):
    t,T,sc=M.sim(key,I0); y=T[:,:7].max(axis=1); k=int(np.argmax(y>=150))
    print(" %s %gA@40kHz t150=%.1f 3秒時 %.0f"%(key,I0,t[k] if y[k]>=150 else 9999,np.interp(3,t,y)),flush=True)
T5.FSW=20e3
print("== スイッチング損失の感度（stall 30A 3秒時温度）",flush=True)
base=(T5.TON,T5.TOFF)
for sc_ in (1.0,1.5,2.0):
    T5.TON,T5.TOFF=base[0]*sc_,base[1]*sc_
    t,T,sc=M.sim("stall",30); y=T[:,:7].max(axis=1); k=int(np.argmax(y>=150))
    print(" swx%.1f t150=%.1f 3秒時 %.0f"%(sc_,t[k] if y[k]>=150 else 9999,np.interp(3,t,y)),flush=True)
T5.TON,T5.TOFF=base
