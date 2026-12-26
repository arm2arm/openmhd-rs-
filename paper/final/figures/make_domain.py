"""Schematic for the gas and dust runs. Run from paper/final/figures."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle, Arc

INK, X, Y, Z = '#153046', '#b84822', '#006f69', '#5353a0'
plt.rcParams.update({'font.size': 13, 'font.family': 'DejaVu Sans', 'text.color': INK})
fig = plt.figure(figsize=(14, 4.65))
axes = [fig.add_axes([l, .03, w, .94]) for l, w in
        [(.003, .307), (.319, .324), (.654, .342)]]
for ax, title in zip(axes, ['Co-rotating patch', 'View along $z$', 'View along $y$']):
    ax.set(aspect='equal', xlim=(-1.5, 1.5), ylim=(-1.5, 1.5))
    ax.axis('off')
    ax.text(0, 1.30, title, size=16, weight='bold', ha='center')


def arrow(ax, a, b, color, width=1.8):
    ax.annotate('', xy=b, xytext=a, arrowprops=dict(
        arrowstyle='-|>', color=color, lw=width, shrinkA=0, shrinkB=0, mutation_scale=14))


def label(ax, x, y, text, color=INK, **kw):
    ax.text(x, y, text, color=color, va='center', ha='center', **kw)


a, b, c = axes
centre = (-.27, .03)
a.add_patch(Circle(centre, 1.01, fc='#eaf4f5', ec='none'))
for radius in (.4, .58, .77, .98):
    a.add_patch(Circle(centre, radius, fc='none', ec=Y,
                       alpha=.65 if radius == .77 else .23, ls='--' if radius == .77 else '-'))
a.add_patch(Arc(centre, 1.54, 1.54, theta1=61, theta2=142, color=Y, lw=2))
arrow(a, (-.848, .539), (-.912, .46), Y)
a.add_patch(Circle(centre, .11, fc='#e8a43a'))
label(a, -.27, -.23, 'Star')
a.add_patch(Rectangle((.36, -.11), .28, .28, fc='#f9decd', ec=X, lw=1.8))
arrow(a, (.50, .03), (1.22, .03), X)
arrow(a, (.50, .03), (.50, .73), Y)
label(a, 1.30, .055, '$x$', X, size=15)
label(a, .65, .71, '$y$', Y, size=15)
a.plot([.64, .90], [-.11, -.45], color=INK, lw=1)
label(a, .94, -.57, 'Box')
label(a, 0, -1.27, 'Schematic disc', size=12)
b.add_patch(Rectangle((-.85, -.85), 1.70, 1.70, fc='#f4f8fa', ec='none'))
for s in [-1, 1]:
    b.plot([-.85, .85], [.85*s]*2, color=Y, lw=3)
    b.plot([.85*s]*2, [-.85, .85], color=X, lw=3)
    arrow(b, (.43*s, .26*s), (.43*s, -.33*s), Y)
    label(b, 1.07*s, 0, '$+x$' if s == 1 else '$-x$', X)
label(b, 0, 1.02, 'Periodic in $y$', Y)
b.plot([-.85, .85], [.425, .425], color=X, ls='--', lw=1)
b.scatter([-.85, .85], [.425, -.17], s=85, color=X)
arrow(b, (.72, .425), (.72, -.17), X)
label(b, -.05, -.62, r'$\Delta y=-0.35\,L_y$', X, size=12)
label(b, 0, -1.05, 'Sliding radial faces', X)
label(b, 0, -1.29, 'One example of the shift', size=11)
c.add_patch(Rectangle((-1.16, -.56), 2.32, 1.12, fc='#f5f5fc', ec='none'))
for s in [-1, 1]:
    c.plot([-1.16, 1.16], [.56*s]*2, color=Z, lw=2.6)
    c.plot([s*1.16]*2, [-.56, .56], color=X, lw=2.1)
    label(c, 0, s*.995, 'Vacuum for gravity', Z, size=12)
    label(c, 0, s*.713, r'Wall at $z=+3H_0$' if s>0 else r'Wall at $z=-3H_0$', Z)
    arrow(c, (-.83, .4*s), (-.83, .10*s), INK, 1.4)
    arrow(c, (.83, .4*s), (.83, .10*s), INK, 1.4)
c.plot([-1.16, 1.16], [0, 0], ls='--', lw=1, color='#6f8593')
label(c, 0, .20, 'Gas and dust', size=12)
label(c, 0, -.20, r'$g_{z,\star}=-\Omega^2 z$', size=13)
label(c, 0, -1.29, 'Vertical scale enlarged', size=11)
fig.savefig('v20_domain.png', dpi=190)
