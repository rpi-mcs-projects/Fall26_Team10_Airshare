"""AirShare demo (simulation).

1. Emitter E broadcasts two tones.
2. Nodes A, B, C each estimate their own LO offset from the tones.
3. A and B send BPSK at the same time on the same frequency; C receives.
   AirShare off: the points smear.  AirShare on: 4 fixed points.

Run:  python demo.py
"""
import numpy as np
import matplotlib.pyplot as plt

import airshare_lib as al
from node import Node, make_radio
from radio_sim import SimAir

# ---------------- the network ----------------
air = SimAir(snr_db=15, seed=1)                      # simulated air, 15 dB SNR

E = Node(make_radio('sim', air=air, name='E', lo_offset=0.0), 'E')   # emitter = reference
A = Node(make_radio('sim', air=air, name='A'), 'A', mod='bpsk')      # transmitter
B = Node(make_radio('sim', air=air, name='B'), 'B', mod='bpsk')      # transmitter
C = Node(make_radio('sim', air=air, name='C'), 'C', mod='bpsk')      # receiver

air.set_gain('A', 'C', 1.0)          # A is the stronger link,
air.set_gain('B', 'C', 0.5j)         # B half as strong, so the 4 points never overlap

bits_A = al.payload_bits('bpsk', seed=1)
bits_B = al.payload_bits('bpsk', seed=2)

# ---------------- 1. emitter sends the tones ----------------
E.become_emitter()

# ---------------- 2. every node estimates its own offset ----------------
print('Node   true offset (Hz)   estimated (Hz)')
for n in (A, B, C):
    n.sync()
    print(f'  {n.name}    {n.radio.lo_offset:12.2f}     {n.lo_hat:12.2f}')
air.advance(40000)                   # time moves on

# ---------------- 3. A and B send together, C receives ----------------
fig, ax = plt.subplots(1, 2, figsize=(9, 4.5))
for i, correct in enumerate((False, True)):
    for n in (A, B, C):
        n.correct = correct          # AirShare off / on

    A.send(bits_A)
    B.send(bits_B)
    res = C.receive(f_ch=0)
    eq = res['eq'] / np.sqrt(np.mean(abs(res['eq']) ** 2))   # unit average power, for plotting

    sA = 1 - 2 * bits_A              # +1/-1 that A sent
    sB = 1 - 2 * bits_B
    for a in (1, -1):
        for b in (1, -1):
            k = (sA == a) & (sB == b)
            ax[i].plot(eq[k].real, eq[k].imag, '.', markersize=3,
                       label=f'A {a:+d}, B {b:+d}')
    ax[i].set(xlim=(-2, 2), ylim=(-2, 2), aspect='equal', xlabel='I', ylabel='Q',
              title='AirShare ON' if correct else 'AirShare OFF')
    ax[i].grid(True)

    air.advance(40000)               # next round in a fresh time window

ax[1].legend(fontsize=8, loc='lower right')
fig.suptitle('A and B transmit BPSK together on the same frequency; C receives')
fig.tight_layout()
fig.savefig('demo.png', dpi=120)
plt.show()
