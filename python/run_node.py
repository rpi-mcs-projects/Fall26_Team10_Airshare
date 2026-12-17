"""Run ONE node on a PlutoSDR(+). One process per board.

Roles
  emitter      broadcast the tones (add --data to also send a frame on TX2)
  tx           loop: stop own TX -> sync to the tones -> send the frame (repeated) -> wait
  rx           loop: sync -> receive a frame on --ch -> print BER, plot the constellation
  emitter_rx   emitter + receiver on one board (the 2-board demo)

2-board, same-frequency demo
  board A:  python run_node.py --role emitter_rx --uri ip:192.168.2.1 --data --mod bpsk
  board B:  python run_node.py --role tx         --uri ip:192.168.3.1 --mod bpsk --seed 2
  then restart B with --no-correct to see the same thing without AirShare.
"""
import argparse
import time

import numpy as np

import config as C
import airshare_lib as al
from node import Node, SyncError, make_radio


def parse():
    p = argparse.ArgumentParser()
    p.add_argument('--role', required=True, choices=['emitter', 'tx', 'rx', 'emitter_rx'])
    p.add_argument('--uri', default='ip:192.168.2.1')
    p.add_argument('--fc', type=float, default=C.FC, help='carrier (Hz)')
    p.add_argument('--ch', type=float, default=0.0, help='data channel (Hz from carrier)')
    p.add_argument('--mod', default='qpsk', choices=['qpsk', 'bpsk'])
    p.add_argument('--seed', type=int, default=C.PAYLOAD_SEED, help='payload seed')
    p.add_argument('--data', action='store_true', help='emitter also sends a frame on TX2')
    p.add_argument('--no-correct', action='store_true', help='turn AirShare correction off')
    p.add_argument('--rx-fix', action='store_true', help='receiver-side offset fix (comparison)')
    p.add_argument('--rx-gain', type=float, default=30)
    p.add_argument('--tx-gain', type=float, default=-10)
    p.add_argument('--resync', type=float, default=2.0, help='seconds between re-syncs (tx)')
    p.add_argument('--n-loops', type=int, default=0, help='stop after N loops (0 = forever)')
    return p.parse_args()


def run_tx(node, bits, a):
    node.radio.tx_stop()                       # own signal would mask the tones
    node.sync()
    node.send(bits, cyclic=True)
    print(f'tx: lo_hat {node.lo_hat:+9.2f} Hz '
          f'(tone SNR {node.last_sync["tone_snr_db"]:.1f} dB), sending')
    time.sleep(a.resync)


def run_rx(node, bits, a, ax, plt):
    node.sync()                                # emitter_rx: lo_hat stays 0
    res = node.receive(a.ch, mod=a.mod, rx_cfo_fix=a.rx_fix)
    ber = np.mean(res['bits'] != bits)
    print(f'rx: lo_hat {node.lo_hat:+9.2f} Hz, frame quality {res["sync_quality"]:.2f}, '
          f'BER vs seed {a.seed}: {ber:.4f}')
    ax.cla()
    ax.plot(res['eq'].real, res['eq'].imag, '.', ms=2)
    ax.set(xlim=(-2, 2), ylim=(-2, 2), aspect='equal',
           title=f'{"AirShare" if node.correct else "No correction"}, BER {ber:.3f}')
    ax.grid(True)
    plt.pause(0.2)


def main():
    a = parse()
    radio = make_radio('pluto', uri=a.uri, fc=a.fc, rx_gain=a.rx_gain, tx_gain=a.tx_gain)
    node = Node(radio, a.uri, f_ch=a.ch, mod=a.mod)
    node.correct = not a.no_correct
    bits = al.payload_bits(a.mod, seed=a.seed)
    print(f'{node.name}: role {a.role}, fc {a.fc / 1e6:.3f} MHz, channel {a.ch / 1e3:+.0f} kHz, '
          f'{a.mod}, correction {"ON" if node.correct else "OFF"}')

    if a.role in ('emitter', 'emitter_rx'):
        node.become_emitter(bits if a.data else None)
    if a.role in ('rx', 'emitter_rx'):
        import matplotlib.pyplot as plt
        plt.ion()
        _, ax = plt.subplots(figsize=(5, 5))

    loop = 0
    try:
        while a.n_loops == 0 or loop < a.n_loops:
            loop += 1
            try:
                if a.role == 'emitter':
                    print('emitting tones' + (' + data on TX2' if a.data else ''))
                    time.sleep(a.resync)
                elif a.role == 'tx':
                    run_tx(node, bits, a)
                else:
                    run_rx(node, bits, a, ax, plt)
            except SyncError as e:
                print(f'sync failed: {e}')
                time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        node.radio.tx_stop()


if __name__ == '__main__':
    main()
