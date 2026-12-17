"""AirShare demo on two PlutoSDR+ boards (both connected to this laptop).

  board 1: emitter (tones on TX1) + transmitter A (BPSK frames on TX2) + receiver (RX1)
  board 2: transmitter B: listens to the tones, corrects its offset, sends a carrier

Board 2 sends a plain carrier, not data: the two boards share no time reference, so
B's symbols would not line up with A's. A carrier needs no timing and still shows
whether B's phase is fixed relative to board 1's.

At board 1:  y = h_A * s_A + h_B * carrier
  AirShare OFF: B's carrier spins  -> two circles
  AirShare ON : B's carrier stands -> two fixed points (A's +1 and -1, shifted by h_B)

Before running
  pip install pyadi-iio numpy scipy matplotlib
  Both boards in 2R2T mode, and each with its own address (`iio_info -s` lists them).
  Set URI_1 / URI_2 below. Start with TX_GAIN_1 low: board 1 hears its own TX2 loudly.

Run:  python demo_pluto.py
"""
import time

import numpy as np
import matplotlib.pyplot as plt

import config as C
import airshare_lib as al
from node import Node, make_radio

# ---------------- settings ----------------
URI_1 = 'ip:192.168.2.1'     # board 1 (emitter + A + receiver)
URI_2 = 'ip:192.168.3.1'     # board 2 (B)
FC = 435e6                   # carrier (Hz)
CH = 300e3                   # data channel; away from 0 Hz, where DC leakage sits
RX_GAIN = 30                 # dB, board 1
RX_GAIN_2 = 30               # dB, board 2 (it hears the tones from the other board)
TX_GAIN_1 = -30              # dB, board 1 (kept low: its RX is next to its own TX)
TX_GAIN_2 = 0                # dB, board 2
N_CARRIER = 2 ** 20          # carrier buffer (~1 s), repeated by the board

# ---------------- the two boards ----------------
board1 = Node(make_radio('pluto', uri=URI_1, fc=FC, rx_gain=RX_GAIN, tx_gain=TX_GAIN_1),
              'board1', f_ch=CH, mod='bpsk')
board2 = Node(make_radio('pluto', uri=URI_2, fc=FC, rx_gain=RX_GAIN_2, tx_gain=TX_GAIN_2),
              'board2', f_ch=CH, mod='bpsk')
bits_A = al.payload_bits('bpsk', seed=1)


def send_carrier(node, correct):
    """B: a carrier at CH, pre-corrected by its own offset when `correct` is True.
    The frequency is rounded so the buffer holds a whole number of cycles (no phase jump
    when the board repeats it); the rounding error is below FS / N_CARRIER / 2 = 0.5 Hz."""
    f = CH - (node.lo_hat if correct else 0.0)
    f = round(f * N_CARRIER / C.FS) * C.FS / N_CARRIER
    node.radio.tx(0.7 * np.exp(2j * np.pi * f * np.arange(N_CARRIER) / C.FS), cyclic=True)


# ---------------- 1. board 1: tones on TX1, A's frames on TX2 ----------------
board1.become_emitter(bits_A)
time.sleep(0.5)

# ---------------- 2. board 2 estimates its offset from the tones ----------------
board2.radio.tx_stop()
board2.sync()
s = board2.last_sync
print(f'board 2 offset relative to board 1: {board2.lo_hat:+.2f} Hz '
      f'(tone SNR {s["tone_snr_db"]:.1f} dB, tone spacing {s["spacing"] / 1e3:.3f} kHz)')

# ---------------- 3. B sends, board 1 receives: OFF, then ON ----------------
fig, ax = plt.subplots(1, 2, figsize=(9, 4.5))
for i, correct in enumerate((False, True)):
    send_carrier(board2, correct)
    time.sleep(0.5)                                  # let the new buffer start
    res = board1.receive(CH, mod='bpsk')             # board 1 is the reference: no correction
    eq = res['eq'] / np.sqrt(np.mean(abs(res['eq']) ** 2))
    sA = 1 - 2 * bits_A
    for a, col in ((1, 'tab:blue'), (-1, 'tab:red')):
        ax[i].plot(eq[sA == a].real, eq[sA == a].imag, '.', ms=3, color=col, label=f'A sent {a:+d}')
    ax[i].set(xlim=(-2, 2), ylim=(-2, 2), aspect='equal', xlabel='I', ylabel='Q',
              title=f'AirShare {"ON" if correct else "OFF"} (frame quality {res["sync_quality"]:.2f})')
    ax[i].grid(True)
    print(f'{"ON " if correct else "OFF"}: frame quality {res["sync_quality"]:.2f}')

ax[1].legend(fontsize=8, loc='lower right')
fig.suptitle('Board 1 receives A (its own TX2) + B (board 2) on the same frequency\n'
             f'Board 2 offset: {board2.lo_hat:+.2f} Hz ({board2.lo_hat / FC * 1e6:+.2f} ppm)   |   '
             f'tone SNR: {s["tone_snr_db"]:.1f} dB   |   tone spacing: {s["spacing"] / 1e3:.3f} kHz',
             fontsize=10)
fig.tight_layout()
fig.savefig('demo_pluto.png', dpi=120)

board1.radio.tx_stop()
board2.radio.tx_stop()
plt.show()