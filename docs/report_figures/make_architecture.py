import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 7.5, 'mathtext.fontset': 'dejavusans'})
fig = plt.figure(figsize=(7.0, 2.55)); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 14.75); ax.set_ylim(0, 5.1); ax.axis('off')
def box(x, y, w, h, t, fc='white', ec='#111', ls='-', bold=False, fs=7.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.02,rounding_size=0.1', fc=fc, ec=ec, lw=1.0, ls=ls))
    ax.text(x + w/2, y + h/2, t, ha='center', va='center', fontsize=fs, weight='bold' if bold else 'normal')
def arr(x1, y1, x2, y2, ls='-', c='#111'):
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle='-|>', lw=0.9, color=c, ls=ls, mutation_scale=8, shrinkA=0, shrinkB=0))
beige, grey, accent = '#E9E6DF', '#f0f0f0', '#F6E3CF'
# emitter
box(0.15, 1.9, 1.7, 1.3, 'Emitter\ntwo tones\n$f_1, f_2$', fc=beige, bold=True)
arr(1.85, 3.15, 2.45, 4.0, ls='--'); arr(1.85, 1.95, 2.45, 1.2, ls='--')
# row labels
ax.text(2.5, 4.85, '(a) AirShare [1]: analog clock sharing, extra hardware per node', fontsize=8, weight='bold', va='center')
ax.text(2.5, 2.35, '(b) This work: digital offset estimation and correction, unmodified SDR', fontsize=8, weight='bold', va='center')
# row a
ya, h, W = 3.55, 0.9, 1.8
xa = [2.5, 4.55, 6.6, 8.65, 10.7]
ta = ['RF front end\n(both tones)', 'Square\n(analog mixer)', 'Band-pass at\n$f_2-f_1$', 'Beat replaces\nthe crystal at\nthe PLL input', 'Every carrier\nbuilt from the\nshared clock']
for i, (x, t) in enumerate(zip(xa, ta)):
    box(x, ya, W, h, t, fc=grey)
    if i: arr(xa[i-1] + W, ya + h/2, x, ya + h/2)
ax.text(12.65, ya + h/2, 'uses the tone\n$\\mathbf{difference}$;\nown offset\ncancels', fontsize=7, va='center')
# row b
yb = 0.95
xb = [2.5, 4.55, 6.6, 8.65]
tb = ['SDR receive\n(own LO shifts\ntones by $-d$)', 'Hann window,\n8$\\times$ zero-padded\nFFT', 'Parabola\nthrough 3\ntop bins', '$\\hat d=-(\\hat f_1+\\hat f_2)/2$\n+ spacing and\nSNR checks']
for i, (x, t) in enumerate(zip(xb, tb)):
    box(x, yb, W, h, t, fc=accent if i else 'white', fs=7.2)
    if i: arr(xb[i-1] + W, yb + h/2, x, yb + h/2)
yc = yb + h/2                                   # branch height
ty, ry = yc + 0.43, yc - 0.43                   # Tx / Rx box centres, symmetric about yc
box(10.75, ty - 0.31, 1.8, 0.62, 'Tx: $x\\,e^{-j2\\pi\\hat d n/f_s}$', fc=accent, fs=7.2)
box(10.75, ry - 0.31, 1.8, 0.62, 'Rx: $r\\,e^{+j2\\pi\\hat d n/f_s}$', fc=accent, fs=7.2)
ax.plot([10.45, 10.55], [yc, yc], color='#111', lw=0.9)
ax.plot([10.55, 10.55], [ry, ty], color='#111', lw=0.9)
arr(10.55, ty, 10.75, ty); arr(10.55, ry, 10.75, ry)
ax.text(12.7, yc, 'uses the tone\n$\\mathbf{positions}$;\ncommon shift\n= own offset;\nLO untouched', fontsize=7, va='center')
fig.savefig('fig/arch.pdf'); fig.savefig('fig/arch.png', dpi=200)
