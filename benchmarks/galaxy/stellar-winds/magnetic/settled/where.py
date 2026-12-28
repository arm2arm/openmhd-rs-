# Bins the tables of the test settled_where: python where.py, with the tables in tab/.

import numpy as np,sys
C='name x y z volume density pressure vx vy vz metals offset low high faces support reach failed az ax ay_ az_ bx by bz'.split()
def load(k):
    a=np.fromfile(f'tab/{k}.table','<f4').reshape(-1,25).astype(float)
    t=dict(zip(C,a.T)); t['h']=1e3*np.cbrt(t['volume']); t['r']=np.hypot(t['x'],t['y']); t['q']=np.hypot(t['r']/9,t['z']/.6)
    ex=a[:,19:22]; fi=a[:,22:25]; t['B']=np.linalg.norm(ex,axis=1); t['e']=np.linalg.norm(ex-fi,axis=1); t['s']=t['name']%5==0; return t
if __name__=='__main__':
  for k in ['thermal-refined','thermal-state','kinetic-refined','kinetic-state']:
    t=load(k); s=t['s']; v=t['volume']; ref=(v*t['B'])[s].sum(); err=v*t['e']
    print('\n##',k,'l1 %.4f'%(err[s].sum()/ref))
    large=(t['h']>48)&(t['q']<1); s1=t['h']<=48
    def row(lab,m):
        m=m&s
        if m.any(): print('%-26s n %7d vol%% %5.1f ref%% %5.1f err%% %5.1f local %.3f h %.1f off %.3f low %.3f supp %d'%(lab,5*m.sum(),100*v[m].sum()/v[s&(t['q']<1)].sum(),100*(v*t['B'])[m].sum()/ref,100*err[m].sum()/err[s].sum(),err[m].sum()/max((v*t['B'])[m].sum(),1e-99),t['h'][m].mean(),np.median(t['offset'][m]),np.median(t['low'][m]),np.median(t['support'][m])))
    for a,b in zip([0,.25,.5,.75,.9,1,1.05],[.25,.5,.75,.9,1,1.05,9]): row(f'q {a}-{b}',(t['q']>=a)&(t['q']<b))
    for a,b in zip([0,1,2,3,4.5,6,7.5,9],[1,2,3,4.5,6,7.5,9,9.5]): row(f'r {a}-{b}',(t['r']>=a)&(t['r']<b))
    for a,b in zip([0,.05,.1,.2,.3,.4,.5,.6],[.05,.1,.2,.3,.4,.5,.6,.9]): row(f'|z| {a}-{b}',(abs(t['z'])>=a)&(abs(t['z'])<b))
    for a,b in zip([0,30,36,40,44,48,55,65,80,120],[30,36,40,44,48,55,65,80,120,900]): row(f'h {a}-{b} q<1',(t['h']>=a)&(t['h']<b)&(t['q']<1))
    for a,b in zip([0,.05,.1,.2,.3,.5],[.05,.1,.2,.3,.5,9]): row(f'offset {a}-{b} q<1',(t['offset']>=a)&(t['offset']<b)&(t['q']<1))
    o=t['support']>256; f=t['failed']>0
    print('support>256',o.sum(),'failed',f.sum()); 
    for i in np.flatnonzero(f)[:40]: print('  r %.2f z %.3f q %.3f h %.0f supp %d vz %.0f off %.2f'%(t['r'][i],t['z'][i],t['q'][i],t['h'][i],t['support'][i],t['vz'][i],t['offset'][i]))
