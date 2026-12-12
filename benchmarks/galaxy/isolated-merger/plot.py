"""Replot the tagged cores and the independent isolated-disk control from CSV."""
from pathlib import Path
import sys
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator

src, out = map(Path, sys.argv[1:])
h = np.genfromtxt(src/'history.csv', names=True, delimiter=',')
t=h['t_myr']/1000
assert len(h)==386 and t[-1]==7.7 and np.all(np.diff(t)>0)
bg,ink,muted,grid = '#081521','#f2f6fc','#abc3d4','#273746'
gas,halo,control = '#70e0d9','#ffb467','#ff81ad'
plt.rcParams.update({'font.family':'DejaVu Sans','axes.facecolor':bg,'axes.edgecolor':grid,
                     'figure.facecolor':bg,'text.color':ink,'axes.labelcolor':muted,
                     'xtick.color':muted,'ytick.color':muted,'font.size':12,'axes.spines.top':False,
                     'axes.spines.right':False,'axes.labelpad':8})
fig, axes = plt.subplots(1,2,figsize=(14,7),dpi=160)
fig.subplots_adjust(left=.071,right=.965,top=.74,bottom=.22,wspace=.22)
fig.text(.035,.912,'The first encounter and the common remnant',fontsize=23,weight='bold')
fig.text(.035,.852,'Two live halos and two planar gas disks     /     386 outputs, every 20 Myr     /     96 cores for the pair',color=muted)
for ax in axes:
    ax.set_xlim(0,7.77)
    ax.set_xticks([0,1,2,3,4,5,6,7,7.7])
    ax.set_xlabel('Elapsed time  (Gyr)')
    ax.grid(axis='y',color=grid,linewidth=.9)
    ax.tick_params(length=0,pad=7)
    ax.axvline(4.06,color=muted,alpha=.55,lw=1,ls=':')
a,b=axes
a.set_title('Distance between the original cores',loc='left',pad=14,fontsize=15,weight='bold')
a.set_ylabel('Separation  (kpc, log scale)')
a.set_yscale('log')
a.set_ylim(.005,1300)
a.set_yticks([.01,.1,1,10,100,1000],labels=['0.01','0.1','1','10','100','1,000'])
a.yaxis.set_minor_locator(FixedLocator([]))
a.axvspan(6.94,7.70,color=gas,alpha=.10)
a.plot(t,h['gas_kpc'],lw=2.3,color=gas,label='Gas')
a.plot(t,h['halo_kpc'],lw=1.5,color=halo,dashes=(3,3),label='Dark matter')
a.annotate('First pass\n31.75 kpc',xy=(4.06,31.75),xytext=(2.18,1.96),
           arrowprops={'arrowstyle':'->','color':muted,'lw':1.2},color=ink,fontsize=11)
a.annotate('6.94–7.70 Gyr\nBoth within limits',xy=(7.30,6),xytext=(4.92,710),va='top',
           arrowprops={'arrowstyle':'->','color':muted,'lw':1.2},color=ink,fontsize=11)
a.legend(loc='lower left',frameon=False,fontsize=11)
b.set_title('Gas contraction with and without a partner',loc='left',pad=14,fontsize=15,weight='bold')
b.set_ylabel('Gas half-mass radius  (kpc)')
b.set_ylim(0,6.6)
b.plot(t,h['gas_a_r50'],color=gas,lw=1.8,label='Disk A')
b.plot(t,h['gas_b_r50'],color=halo,lw=1.7,label='Disk B')
b.plot(t,h['alone_gas_r50'],color=control,lw=1.9,dashes=(4,2),label='Isolated disk')
b.legend(loc='upper right',frameon=False,fontsize=11)
b.annotate('The isolated disk had already\ncontracted to 2.20 kpc by first pass.',xy=(4.06,h['alone_gas_r50'][203]),xytext=(1.87,4.24),
           arrowprops={'arrowstyle':'->','color':muted,'lw':1.2},color=ink,fontsize=11)
fig.text(.035,.065,'The central gas is under-resolved. The measured core separations are smaller than the 1.1 kpc gravity softening at the last output.',color=muted,fontsize=11)
out.mkdir(parents=True,exist_ok=True)
fig.savefig(out/'history.png',facecolor=bg)
