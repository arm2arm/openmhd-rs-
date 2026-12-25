"""Figures of the run to today. usage: plot.py rows.jsonl (maps.npz and halos.npz come from the snapshots)"""
import json, sys, math, os
import numpy as np, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..'))
import today
D=os.path.join(os.path.dirname(os.path.abspath(__file__)),''); rows={r['a']:r for r in map(json.loads,open(D+sys.argv[1]))}; first=min(rows)
older={r['a']:r for r in map(json.loads,open(D+'older.jsonl'))}
INK,MUTE='#1a1a19','#6b6a64'; C=['#2a78d6','#eb6834','#1baf7a','#eda100','#e87ba4','#008300']
plt.rcParams.update({'font.size':11,'font.family':'Helvetica Neue','axes.edgecolor':'#c3c2b7','axes.labelcolor':INK,'text.color':INK,'xtick.color':MUTE,'ytick.color':MUTE,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.color':'#e9e8e2','grid.linewidth':.7,'figure.facecolor':'white','axes.axisbelow':True})
near=lambda a:min(rows,key=lambda x:abs(x-a)); g=lambda a:today.growth(a)
zs=lambda a:'today (z = 0)' if a==1 else f'z = {1/a-1:.2g}'
# Linear spectrum of the initial conditions: Efstathiou form, shape 0.21, sigma8 = 0.9.
G=.21
def shape(k): return k/(1+(6.4*k/G+(3*k/G)**1.5+(1.7*k/G)**2)**1.13)**(2/1.13)
K=np.geomspace(1e-4,300,20000); W=lambda y:np.where(y<1e-2,1-y*y/10,3*(np.sin(y)-y*np.cos(y))/y**3)
var=lambda R:np.trapezoid(shape(K)*W(K*R)**2*K**3,np.log(K))/(2*np.pi**2)
A=.81/var(8.); D0=g(1.)
def pk():
    f,ax=plt.subplots(1,2,figsize=(11,4.4),layout='constrained'); n=np.arange(1,33); k=2*np.pi*n/today.BOX
    for c,a in zip(C,[.125,.25,.5,1.]):
        if a not in rows: continue
        ax[0].loglog(k,rows[a]['power'],color=c,lw=2,label=zs(a)); ax[0].loglog(k,np.array(rows[first]['power'])*(g(a)/g(first))**2,color=c,lw=1.2,ls=(0,(4,3)))
    ax[0].plot([],[],color=MUTE,lw=1.2,ls=(0,(4,3)),label='linear growth of the start'); ax[0].legend(frameon=False,fontsize=9.5,loc='lower left')
    ax[0].set(xlabel='wavenumber k  [h/Mpc]',ylabel='power  [(Mpc/h)³]'); ax[0].set_title('Matter power spectrum',loc='left',fontsize=12,weight='bold')
    for c,a in zip(['#1baf7a','#e87ba4'],[.5,max(older)]):
        if a in rows and a in older: ax[1].plot(k,[100*(p/o-1) for p,o in zip(rows[a]['power'],older[a]['power'])],color=c,lw=2,marker='o',ms=4,label=f'z = {1/a-1:.2f}')
    ax[1].axhspan(-1,1,color='#e9e8e2',alpha=.55,lw=0); ax[1].set_xscale('log'); ax[1].set_ylim(-1.25,1.25); ax[1].text(.98,.89,'limit ±1%',transform=ax[1].transAxes,ha='right',va='top',color=MUTE,fontsize=9.5)
    ax[1].legend(frameon=False,fontsize=9.5,loc='lower left'); ax[1].set(xlabel='wavenumber k  [h/Mpc]',ylabel='difference in power  [%]'); ax[1].set_title('Against the older solver',loc='left',fontsize=12,weight='bold')
    f.savefig(D+'dm128-power.png',dpi=150)
def growth_():
    f,ax=plt.subplots(figsize=(7,4.2),layout='constrained'); a=np.array(sorted(rows)); p=np.array([rows[x]['largest'] for x in a])
    ax.loglog(a,[(g(x)/g(first))**2 for x in a],color=MUTE,lw=1.4,ls=(0,(4,3)),label='linear theory'); ax.loglog(a,p/p[0],'o',ms=4,color=C[0],label='simulation'); ax.legend(frameon=False)
    ax.set(xlabel='scale factor a',ylabel='power relative to the start'); ax.annotate(f"today: {100*(p[-1]/p[0]/(g(1.)/g(first))**2-1):.0f}%",(1,p[-1]/p[0]),(-8,-22),textcoords='offset points',ha='right',color=INK); ax.set_title('Growth of the largest waves (|n| ≤ 2)',loc='left',fontsize=12,weight='bold'); f.savefig(D+'dm128-growth.png',dpi=150)
def st(M,a):
    rho=.308*27.75366; R=(3*M/(4*np.pi*rho))**(1/3); s=np.sqrt([A*var(r) for r in R])*g(a)/D0; v=.707*(1.686/s)**2
    return .3222*np.sqrt(2*v/np.pi)*(1+v**-.3)*np.exp(-v/2)*rho/M*np.abs(np.gradient(np.log(s),np.log(M)))  # per ln M, masses in 1e10
def halos():
    h=np.load(D+'halos.npz'); f,ax=plt.subplots(figsize=(7.6,4.8),layout='constrained'); edges=32*2.**np.arange(0,13); M=np.geomspace(32*today.MASS,2e5,80)
    for c,a in zip(C,[.25,.5,1.]):
        s=h[f'a{a:.6f}']; n=np.histogram(s,edges)[0]; m=np.sqrt(edges[1:]*edges[:-1])*today.MASS*1e10; w=n>0; y=n/today.BOX**3/np.log(2)
        ax.loglog(M*1e10,st(M,a),color=c,lw=1.4,ls=(0,(4,3))); ax.errorbar(m[w],y[w],np.minimum(np.sqrt(n[w]),.98*n[w])*y[w]/n[w],fmt='o',ms=6,color=c,lw=1.4,label=zs(a))
    ax.plot([],[],color=MUTE,lw=1.4,ls=(0,(4,3)),label='Sheth & Tormen (1999)'); ax.set_ylim(4e-6,.05); ax.set_xlim(1e11,1e15); ax.legend(frameon=False,loc='lower left')
    ax.set(xlabel='halo mass  [solar masses/h]',ylabel='halos per volume and ln M  [(h/Mpc)³]'); ax.set_title('How many halos of each mass',loc='left',fontsize=12,weight='bold'); f.savefig(D+'dm128-halos.png',dpi=150)
def maps():
    m=np.load(D+'maps.npz'); cm=LinearSegmentedColormap.from_list('dm',['#05060f','#141a4a','#4b2a86','#b0418a','#f28a5b','#fff3d6']); f,axs=plt.subplots(2,3,figsize=(12,8.5),layout='constrained',facecolor='#05060f')
    q=np.exp(-2*np.pi**2*(np.fft.fftfreq(700)[:,None]**2+np.fft.rfftfreq(700)**2)); gaussian_filter=lambda x,*_,**__:np.fft.irfft2(np.fft.rfft2(x)*q,x.shape).clip(0)
    for ax,key in zip(axs.flat,sorted(m.files)):
        a=float(key[1:]); im=ax.imshow(np.log10(gaussian_filter(m[key].astype(float),1.,mode='wrap')+1e-3),origin='lower',cmap=cm,vmin=-.9,vmax=2.1,extent=(0,50,0,50)); ax.set_axis_off(); ax.set_title(zs(round(a,6)),color='white',loc='left',fontsize=13)
    axs[1,0].plot([2,12],[2.2,2.2],color='white',lw=2.5); axs[1,0].text(7,3,'10 Mpc/h',color='white',ha='center',fontsize=11)
    b=f.colorbar(im,ax=axs,shrink=.6,pad=.01); b.set_label('log10 of density / mean density',color='white'); b.ax.tick_params(colors='white'); b.outline.set_visible(False); f.savefig(D+'dm128-maps.png',dpi=130,facecolor=f.get_facecolor())
if __name__=='__main__':
    k=2*np.pi*np.arange(1,33)/today.BOX; q=np.array(rows[first]['power'])/(A*shape(k)*(g(first)/D0)**2); print('start / linear theory:',q.round(3)[[0,1,2,3,7,15,31]],'mean above bin 8',q[8:].mean())
    pk(); growth_(); [fn() for fn,p in ((halos,'halos.npz'),(maps,'maps.npz')) if os.path.exists(D+p)]
