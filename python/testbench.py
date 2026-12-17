"""Testbench: runs on a PC with the simulation end points.

    python testbench.py            # tests + showcase figures (saved in figures/)
    python testbench.py --no-figs  # tests only
"""
import os
import sys
import types

import numpy as np

import config as C
import airshare_lib as al
from node import Node, SyncError, make_radio
from radio_sim import SimAir

FIG_DIR = 'figures'


# ============================ helpers ============================
def network(names_channels, snr_db=20.0, seed=0, emitter='E', **air_kw):
    """Simulated air with an emitter (LO offset 0) and nodes [(name, f_ch), ...]."""
    air = SimAir(snr_db=snr_db, seed=seed, **air_kw)
    E = Node(make_radio('sim', air=air, name=emitter, lo_offset=0.0), emitter)
    E.become_emitter()
    nodes = [Node(make_radio('sim', air=air, name=n), n, f) for n, f in names_channels]
    return air, E, nodes


def fdma_round(air, nodes, correct, bits):
    """Every node sends on its own channel at once; every node decodes all the others.
    Returns (BER over all links, list of equalized symbols)."""
    for nd in nodes:
        nd.correct = correct
        nd.send(bits)
    errs, n_bits, eqs = 0, 0, []
    for rx in nodes:
        for tx in nodes:
            if tx is rx:
                continue
            res = rx.receive(tx.f_ch)
            errs += np.sum(res['bits'] != bits)
            n_bits += len(bits)
            eqs.append(res['eq'])
    air.advance(2 * al.frame_len() + 1000)
    return errs / n_bits, np.concatenate(eqs)


def same_freq_round(air, A, B, Rx, mode):
    """A and B send BPSK at the same time on the same channel to Rx.
    mode: 'none', 'rx_fix' (receiver-side offset estimate) or 'airshare'."""
    bA = al.payload_bits('bpsk', seed=1)
    bB = al.payload_bits('bpsk', seed=2)
    for nd in (A, B, Rx):
        nd.correct = (mode == 'airshare')
        nd.mod = 'bpsk'
    A.send(bA)
    B.send(bB)
    res = Rx.receive(A.f_ch, mod='bpsk', rx_cfo_fix=(mode == 'rx_fix'))
    air.advance(2 * al.frame_len() + 1000)
    combo = (bA == 0).astype(int) + 2 * (bB == 0)     # which (sA, sB) pair was sent
    return res['eq'], combo


def cluster_spread(eq, combo):
    """How well the 4 (sA, sB) clouds stay put: centres from the first 200 symbols,
    mean distance of the last 200 symbols to their own centre."""
    head, tail = slice(0, 200), slice(-200, None)
    centres = {v: eq[head][combo[head] == v].mean() for v in range(4)}
    return np.mean([abs(e - centres[v]) for e, v in zip(eq[tail], combo[tail])])


# ============================ tests ============================
def test_modulation():
    for mod in ('bpsk', 'qpsk'):
        b = np.random.default_rng(0).integers(0, 2, 2000)
        assert np.array_equal(al.demodulate(al.modulate(b, mod), mod), b)


def test_estimator():
    rng = np.random.default_rng(1)
    for d in (0, 850, -4321, 25000):
        r = al.freq_shift(al.tones(C.N_SYNC), -d) * np.exp(2j * np.pi * rng.random())
        r = r + 0.1 * (rng.standard_normal(C.N_SYNC) + 1j * rng.standard_normal(C.N_SYNC))
        d_hat, spacing, snr = al.estimate_lo(r)
        assert abs(d_hat - d) < 1 and abs(spacing - 2 * C.F_TONE) < 2, (d, d_hat, spacing)


def test_sync_fails_without_tones():
    air = SimAir(seed=2)
    nd = Node(make_radio('sim', air=air, name='A'), 'A')
    try:
        nd.sync()
    except SyncError:
        return
    raise AssertionError('sync should fail when no emitter is on')


def test_notch():
    n = np.arange(20000)
    data = np.exp(2j * np.pi * 0.01 * n)                       # something at 10 kHz
    y = al.notch_tones(data + al.tones(20000))[2000:-2000]
    assert np.mean(abs(y - data[2000:-2000]) ** 2) < 1e-3


def test_frame_sync_with_offset():
    rng = np.random.default_rng(3)
    for df in (0, 5e3, -20e3):
        x = al.build_frame(al.payload_bits())
        r = np.concatenate([np.zeros(537), x, np.zeros(400)])
        r = al.freq_shift(r, df) * np.exp(2j * np.pi * rng.random())
        r = r + 0.3 * (rng.standard_normal(len(r)) + 1j * rng.standard_normal(len(r)))
        start, q, df_hat = al.frame_sync(al.matched_filter(r))
        assert start == 537 and abs(df_hat - df) < 300, (df, start, df_hat)


def test_node_sync_accuracy():
    air, E, nodes = network([('A', 0), ('B', 0), ('C', 0)], snr_db=10, seed=4)
    for nd in nodes:
        nd.sync()
        assert abs(nd.lo_hat - nd.radio.lo_offset) < 1, (nd.name, nd.lo_hat, nd.radio.lo_offset)


def test_fdma_links():
    air, E, nodes = network(list(zip('ABC', C.CHANNELS)), snr_db=10, seed=5)
    for nd in nodes:
        nd.sync()
    air.advance(C.N_SYNC)
    bits = al.payload_bits()
    ber_off, _ = fdma_round(air, nodes, False, bits)
    ber_on, _ = fdma_round(air, nodes, True, bits)
    assert ber_off > 0.3 and ber_on == 0, (ber_off, ber_on)


def test_same_frequency():
    air, E, (A, B, Rx) = network([('A', 0), ('B', 0), ('C', 0)], snr_db=20, seed=6)
    air.set_gain('A', 'C', 1.0)
    air.set_gain('B', 'C', 0.5j)
    for nd in (A, B, Rx):
        nd.sync()
    air.advance(C.N_SYNC)
    spread = {m: cluster_spread(*same_freq_round(air, A, B, Rx, m))
              for m in ('none', 'rx_fix', 'airshare')}
    assert spread['airshare'] < 0.1 < spread['rx_fix'] and spread['none'] > 0.1, spread


def test_role_switch():
    """B becomes the emitter; everyone re-syncs to B; links still work."""
    air, E, nodes = network(list(zip('ABC', C.CHANNELS)), snr_db=10, seed=7)
    A, B, Cn = nodes
    E.become_node()
    B.become_emitter()
    for nd in nodes:
        nd.sync()
    for nd in (A, Cn):          # offsets are now relative to B's LO
        assert abs(nd.lo_hat - (nd.radio.lo_offset - B.radio.lo_offset)) < 1
    assert B.lo_hat == 0
    B.become_node()             # stop the tones before B sends data
    air.advance(C.N_SYNC)
    ber, _ = fdma_round(air, nodes, True, al.payload_bits())
    assert ber == 0, ber


def test_pluto_endpoint_with_fake_adi():
    """Checks radio_pluto against a fake pyadi-iio (no hardware): settings, scaling, channels."""
    class FakeSDR:
        def __init__(self, uri):
            self.sent, self.destroyed = None, 0
            self._ctrl = types.SimpleNamespace(find_channel=lambda name, out: object())  # 2R2T board

        def tx(self, data):
            self.sent = data

        def tx_destroy_buffer(self):
            self.destroyed += 1

        def rx(self):
            return np.full(self.rx_buffer_size, 2 ** 11 * (0.5 + 0.5j))

    sys.modules['adi'] = types.SimpleNamespace(ad9361=FakeSDR, Pluto=FakeSDR)
    try:
        radio = make_radio('pluto', uri='ip:fake', fc=2.4e9)
        assert radio.sdr.rx_lo == radio.sdr.tx_lo == int(2.4e9)
        assert radio.sdr.sample_rate == int(C.FS) and radio.sdr.tx_enabled_channels == [0, 1]
        radio.tx(np.ones(100), cyclic=True)
        assert radio.sdr.tx_cyclic_buffer and len(radio.sdr.sent) == 2
        assert np.allclose(radio.sdr.sent[0], radio.TX_SCALE) and np.allclose(radio.sdr.sent[1], 0)
        assert np.allclose(radio.rx(1000), 0.5 + 0.5j)
    finally:
        del sys.modules['adi']


TESTS = [test_modulation, test_estimator, test_sync_fails_without_tones, test_notch,
         test_frame_sync_with_offset, test_node_sync_accuracy, test_fdma_links,
         test_same_frequency, test_role_switch, test_pluto_endpoint_with_fake_adi]


def run_tests():
    failed = 0
    for t in TESTS:
        try:
            t()
            print(f'PASS  {t.__name__}')
        except Exception as e:
            failed += 1
            print(f'FAIL  {t.__name__}: {type(e).__name__}: {e}')
    print(f'\n{len(TESTS) - failed}/{len(TESTS)} tests passed\n')
    return failed


# ============================ showcase figures ============================
def showcase():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    os.makedirs(FIG_DIR, exist_ok=True)

    # ---- 1. separate frequencies: 3 nodes, each decodes the other two ----
    snrs = (-5, 0, 10)
    fig, ax = plt.subplots(len(snrs), 2, figsize=(6.4, 9))
    for i, snr in enumerate(snrs):
        air, E, nodes = network(list(zip('ABC', C.CHANNELS)), snr_db=snr, seed=10 + i)
        for nd in nodes:
            nd.sync()
        air.advance(C.N_SYNC)
        for j, correct in enumerate((False, True)):
            ber, eq = fdma_round(air, nodes, correct, al.payload_bits())
            a = ax[i, j]
            a.plot(eq.real, eq.imag, '.', ms=1.5)
            a.set(xlim=(-2, 2), ylim=(-2, 2), aspect='equal')
            a.grid(True)
            a.set_title(f"{'AirShare on' if correct else 'Correction off'}, "
                        f'SNR {snr} dB, BER {ber:.3f}', fontsize=9)
            print(f'separate frequencies  SNR {snr:3d} dB  correct={correct!s:5}  BER {ber:.4f}')
    fig.tight_layout()
    fig.savefig(f'{FIG_DIR}/scene1_separate_frequencies.png', dpi=120)

    # ---- 2. same frequency: A and B send BPSK together to C ----
    air, E, (A, B, Rx) = network([('A', 0), ('B', 0), ('C', 0)], snr_db=15, seed=20)
    air.set_gain('A', 'C', 1.0 * np.exp(0.3j))
    air.set_gain('B', 'C', 0.5 * np.exp(1.9j))
    for nd in (A, B, Rx):
        nd.sync()
    air.advance(C.N_SYNC)
    fig, ax = plt.subplots(1, 3, figsize=(11, 4))
    titles = {'none': 'No correction', 'rx_fix': 'Receiver-side fix', 'airshare': 'AirShare'}
    for a, mode in zip(ax, titles):
        eq, combo = same_freq_round(air, A, B, Rx, mode)
        for v, lab in enumerate(['(+1,+1)', '(-1,+1)', '(+1,-1)', '(-1,-1)']):
            a.plot(eq[combo == v].real, eq[combo == v].imag, '.', ms=2, label=lab)
        a.set(xlim=(-2, 2), ylim=(-2, 2), aspect='equal', title=titles[mode])
        a.grid(True)
        print(f'same frequency  {mode:8}  cluster spread {cluster_spread(eq, combo):.3f}')
    ax[2].legend(title='(s_A, s_B)', fontsize=8, loc='lower right')
    fig.tight_layout()
    fig.savefig(f'{FIG_DIR}/scene2_same_frequency.png', dpi=120)

    # ---- 3. role switching ----
    air, E, nodes = network(list(zip('ABC', C.CHANNELS)), snr_db=10, seed=30)
    print('\nrole switch: emitter E -> B')
    for emitter in (E, nodes[1]):
        if emitter is not E:
            E.become_node()
            emitter.become_emitter()
        for nd in nodes:
            nd.sync()
        ref = emitter.radio.lo_offset
        for nd in nodes:
            print(f'  emitter {emitter.name}: node {nd.name} lo_hat {nd.lo_hat:9.2f} Hz '
                  f'(true, relative to emitter: {nd.radio.lo_offset - ref:9.2f} Hz)')
        air.advance(C.N_SYNC)
    print(f'\nfigures saved in {FIG_DIR}/')


if __name__ == '__main__':
    n_failed = run_tests()
    if '--no-figs' not in sys.argv:
        showcase()
    sys.exit(1 if n_failed else 0)
