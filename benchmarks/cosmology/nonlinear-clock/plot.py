"""Plot the measured C1 restart window, including rejected coarse schedules."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
from review import HERE, LABELS, POLICY, paired, subcycles

base, extra = paired(), subcycles()
text = '#162D41'
gray = '#536578'
copper, blue, teal = '#B44B2B', '#205D9F', '#007866'
plt.rcParams.update({'font.size': 10, 'font.family': 'DejaVu Sans', 'text.color': text,
                     'axes.labelcolor': gray, 'axes.spines.right': False, 'axes.spines.top': False,
                     'xtick.color': gray, 'ytick.color': gray, 'axes.edgecolor': '#AABAC5'})
fig, axes = plt.subplots(1, 3, figsize=(13.6, 5.45), gridspec_kw={'width_ratios': [1,1,1.08]})
fig.subplots_adjust(left=.07, right=.982, bottom=.22, top=.72, wspace=.34)
fig.text(.032,.907, 'How often must gravity be updated?', weight='bold', fontsize=20)
fig.text(.033,.846,'64³ dark matter particles   /   100 comoving Mpc/h   /   512³ force grid   /   a = 0.59460 to 0.60601',
         color=gray,fontsize=11.5)
methods = [('Shared', copper, 'o'), ('Individual  η = 0.0025', blue, 's'),
           ('Individual  η = 0.000625', teal, '^')]
for ax, (metric, factor, title, ymin, ymax) in zip(axes[:2], [
        ('position_rms_over_softening',1.,'Position RMS / softening',.00042,1.15),
        ('relative_velocity_rms',100.,'Velocity RMS error (%)',.009,14)]):
    ax.set_title(title, fontsize=11, weight='bold', loc='left', pad=12)
    ax.set_yscale('log')
    ax.set_xscale('log', base=2)
    ax.set_xlim(1.7,36)
    ax.set_ylim(ymin,ymax)
    ax.set_xticks([2,4,8,16,31], labels=['2','4','8','16','31'])
    ax.set_xlabel('Common PM intervals', labelpad=6)
    ax.grid(which='major',axis='y',color='#DDE4EB', linewidth=.7)
    ax.set_axisbelow(True)
    limit = POLICY['limits'][metric]*factor
    ax.axhline(limit, color=gray, linewidth=1.1, linestyle='--')
    ax.text(30,limit*1.14,f'Limit {limit:.5g}',ha='right',va='bottom', color=gray, fontsize=9)
    for i, (_, color, marker) in enumerate(methods):
        names = ['coarse','half','quarter']
        if i == 0:
            rows = [base[k] for k in names]
        else:
            rows = [extra[k+('-normal' if i==1 else '-tight')]['metrics'] for k in names]
            if i==1:
                names += ['block','block_half']
                rows += [base[k] for k in names[-2:]]
        ax.plot([LABELS[k] for k in names], [r[metric]*factor for r in rows], marker=marker,
                color=color, markersize=6.5, linewidth=1.65, linestyle='-' if i<2 else ':',
                markerfacecolor='white' if i==2 else color, markeredgewidth=1.15)
    ax.tick_params(which='minor', length=0)
ax=axes[2]
ax.set_title('Elapsed time on Newton (s)', loc='left', fontsize=11,weight='bold',pad=12)
order = ['shared','block_half','block','quarter','half','coarse']
ys = np.arange(len(order))
ax.set_yticks(ys, labels=['61 shared','31 local','16 local','8 shared','4 shared','2 shared'])
ax.set_ylim(-.6,5.6)
ax.invert_yaxis()
ax.set_xlim(0,875)
ax.set_xticks([0,200,400,600,800])
ax.set_xlabel('Seconds per run', labelpad=6)
for field,shift,color in [('old_seconds',-.164,'#95A6B4'),('new_seconds',.164,blue)]:
    values=[base[key][field] for key in order]
    ax.barh(ys+shift,values,.295,color=color)
    for y,v in zip(ys+shift,values):
        ax.text(v+12,y,str(round(v)),va='center',fontsize=8,color=text)
fig.legend([Line2D([],[],marker=m, color=c, linestyle='-' if m!='^' else ':') for _,c,m in methods],
           [a for a,_,_ in methods], frameon=False, loc='lower left', ncol=3, fontsize=9.4,
           bbox_to_anchor=(.03,.075), columnspacing=1.55)
ax.legend(['Original','Tiled FFT'],loc='upper right',bbox_to_anchor=(1.,-.24),
          frameon=False,ncol=2,fontsize=9.4)
fig.text(.033,.035,'Errors use the same 61-step reference. Timings compare two different nodes, each running six concurrent eight-core jobs.',
         color=gray, fontsize=9.3)
dest=HERE.parents[2]/'docs/images/c1_clock_20261213'
dest.mkdir(exist_ok=True)
fig.savefig(dest/'clocks.png',dpi=154)
