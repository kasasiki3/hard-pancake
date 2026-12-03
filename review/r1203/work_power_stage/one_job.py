import sys, time
sys.argv=['x']
import idrive_sweep as I
t=time.time()
cfg=I.CFGS[0]
r=I.one((cfg,'B',125,40,1))
print(time.time()-t, {k:v for k,v in r[5].items() if k in ('sh_min','ghs_min','gl_min','sp_min','pl')})
