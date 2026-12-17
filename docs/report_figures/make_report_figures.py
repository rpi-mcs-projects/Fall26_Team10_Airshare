import sys; import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'python'))
import numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from scipy.special import erfc
import config as C, airshare_lib as al
from node import Node, make_radio
from radio_sim import SimAir
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 7.5, 'axes.linewidth': 0.6})
def tidy(ax):
    for s in ('top', 'right'): ax.spines[s].set_visible(False)
# ---- CDF (same procedure as the slides) ----
rng = np.random.default_rng(5)
pairs = rng.uniform(-10, 10, (500, 2))*1e-6*C.FC
def est(d, N, snr=10):
    r = al.freq_shift(al.tones(N), -d)*np.exp(2j*np.pi*rng.random()); p = 10**(-snr/10)
    r = r + np.sqrt(p/2)*(rng.standard_normal(N) + 1j*rng.standard_normal(N)); return al.estimate_lo(r)[0]
off = np.sort(abs(pairs[:, 0]-pairs[:, 1])); p = np.arange(1, 501)/500
fig, ax = plt.subplots(figsize=(3.35, 1.95))
ax.semilogx(off, p, lw=1.8, color='#8a8a8a', label='Local crystals')
for N, col, ls in [(32768, '#111', '-'), (65536, '#555', '--'), (131072, '#999', '--')]:
    on = np.sort([abs((a-est(a, N))-(b-est(b, N))) for a, b in pairs])
    ax.semilogx(on, p, lw=1.6 if ls == '-' else 1.3, color=col, ls=ls, label=f'Ours, {N/1e3:.0f} ms')
    print(N, np.median(on), on[474])
print('off', np.median(off), off[474])
ax.set(xlabel='Offset between two nodes (Hz)', ylabel='CDF', xlim=(1e-4, 2e4), ylim=(0, 1)); ax.grid(alpha=.3)
ax.legend(frameon=False, fontsize=6.5, loc='center', bbox_to_anchor=(0.62, 0.62)); tidy(ax)
fig.tight_layout(pad=0.3); fig.savefig('fig/cdf.pdf')
# ---- BER (data from the simulation run used for the slides) ----
snr = np.arange(-10, 1, 2) + 10
ber_air = [0.1724582, 0.1060113, 0.0605604, 0.0227186, 0.0064969, 0.0007460]
ber_none = [0.5039063, 0.5039469, 0.5028076, 0.4884033, 0.4844564, 0.5030518]
x = np.linspace(0, 10, 100); Q = lambda v: 0.5*erfc(v/np.sqrt(2))
fig, ax = plt.subplots(figsize=(3.35, 1.85))
ax.semilogy(x, Q(np.sqrt(10**(x/10))), 'k:', lw=1, label='QPSK theory')
ax.semilogy(snr, ber_none, 'o-', color='#999', lw=1.3, ms=3, label='No correction')
ax.semilogy(snr, ber_air, 'D-', color='#111', lw=1.3, ms=3, label='Ours')
ax.set(xlabel='$E_s/N_0$ (dB)', ylabel='BER', ylim=(1e-4, 1)); ax.grid(alpha=.3, which='both')
ax.legend(frameon=False, fontsize=6.5, loc='lower left'); tidy(ax); fig.tight_layout(pad=0.3); fig.savefig('fig/ber.pdf')
# ---- estimator error vs listening time (data from the slides run) ----
Ns = 2**np.arange(10, 17)
rms = {0: [47.771, 18.291, 6.126, 2.155, 0.689, 0.303, 0.103],
       -10: [13459.97, 8329.923, 1243.333, 7.06, 2.798, 0.872, 0.312],
       -20: [19039.703, 18043.587, 18750.235, 18377.182, 15017.349, 6420.502, 1.084]}
fig, ax = plt.subplots(figsize=(3.35, 2.0))
for s, col in [(0, '#111'), (-10, '#666'), (-20, '#aaa')]:
    s2 = C.TONE_AMP**2/10**(-s/10); crlb = np.sqrt(6*C.FS**2/((2*np.pi)**2*s2*Ns*(Ns**2-1))/2)
    ax.loglog(Ns/1e3, rms[s], 'o-', color=col, lw=1.3, ms=3, label=f'{s} dB SNR')
    ax.loglog(Ns/1e3, crlb, ':', color=col, lw=1)
ax.axvline(32.768, color='#c07a3a', lw=1, ls='--'); ax.text(36, 1e3, 'our\nwindow', color='#a0602a', fontsize=6.5)
ax.plot([], [], 'k:', label='Cramér–Rao bound')
ax.set(xlabel='Listening time (ms)', ylabel='RMS offset error (Hz)'); ax.grid(alpha=.3)
ax.legend(frameon=False, fontsize=6.5, loc='lower left'); tidy(ax); fig.tight_layout(pad=0.3); fig.savefig('fig/window.pdf')
# ---- same frequency ----
air = SimAir(snr_db=15, seed=2)
E = Node(make_radio('sim', air=air, name='E', lo_offset=0.0), 'E'); E.become_emitter()
A, B, Rx = [Node(make_radio('sim', air=air, name=n), n, mod='bpsk') for n in 'ABC']
air.set_gain('A', 'C', 1.0); air.set_gain('B', 'C', 0.5j)
for n in (A, B, Rx): n.sync()
air.advance(40000)
bA, bB = al.payload_bits('bpsk', seed=1), al.payload_bits('bpsk', seed=2); sA, sB = 1-2*bA, 1-2*bB
fig, axs = plt.subplots(1, 3, figsize=(3.35, 1.55))
cols = {(1, 1): '#1f77b4', (1, -1): '#ff7f0e', (-1, 1): '#2ca02c', (-1, -1): '#d62728'}
for ax, (m, t) in zip(axs, [('none', 'No correction'), ('rx_fix', 'Receiver fix'), ('airshare', 'Ours')]):
    for n in (A, B, Rx): n.correct = (m == 'airshare')
    A.send(bA); B.send(bB); res = Rx.receive(0, rx_cfo_fix=(m == 'rx_fix')); air.advance(40000)
    eq = res['eq']/np.sqrt(np.mean(abs(res['eq'])**2))
    for (a, b), c in cols.items():
        k = (sA == a) & (sB == b); ax.plot(eq[k].real, eq[k].imag, '.', ms=1, color=c, label=f'({a:+d},{b:+d})')
    ax.set(xlim=(-1.9, 1.9), ylim=(-1.9, 1.9), aspect='equal', xticks=[], yticks=[]); ax.set_title(t, fontsize=7)
h, l = axs[2].get_legend_handles_labels()
fig.legend(h, l, loc='lower center', ncol=4, fontsize=6, markerscale=5, frameon=False, title='$(s_A, s_B)$', title_fontsize=6)
fig.tight_layout(rect=(0, 0.17, 1, 0.97), pad=0.4, w_pad=0.3); fig.subplots_adjust(top=0.86); fig.savefig('fig/samefreq.pdf')
