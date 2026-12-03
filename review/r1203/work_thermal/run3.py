exec(open("ext_plate.py",encoding="utf-8").read())
def tmax(key,I):
    t,T,sc=M.sim(key,I); return T[:,:7].max(axis=1)[-1]
def cont(keyf, lim=125.0, lo=3, hi=40):
    for _ in range(8):
        mid=(lo+hi)/2
        if tmax(keyf(mid),mid)<lim: lo=mid
        else: hi=mid
    return lo
print("PLATE 735 continuous by D",flush=True)
for D in (0.5,0.8,0.95):
    print(" D=%.2f cont %.1fA (電解 %.1fA)"%(D,cont(lambda i,D=D:"d735_%g_%g"%(i,D)),9.0/math.sqrt(D*(1-D))),flush=True)
for I in (25,30,35):
  for D in (0.85,):
    t,T,sc=M.sim("d735_%g_%g"%(I,D),I); y=T[:,:7].max(axis=1); k=int(np.argmax(y>=150))
    print(" plate I=%g D=%.2f t150=%.1f"%(I,D,t[k] if y[k]>=150 else 9999),flush=True)
