"""Simulation end points: radios that share one simulated air (runs on a laptop).

Same interface as radio_pluto.PlutoRadio:
    radio.tx(x, cyclic=False)   x: 1-D array (TX1) or a list [TX1, TX2]
    radio.tx_stop()
    radio.rx(n) -> n complex samples

Time is a global sample counter `air.now` that only moves when the script calls
air.advance(n). A transmission starts at now + a random delay (the same delay for every
transmission launched at the same `now`); rx(n) returns the window [now, now + n).
Each radio has an LO offset; each link has a complex gain. A radio does not hear itself.
"""
import numpy as np

import config as C


class SimAir:
    def __init__(self, snr_db=20.0, ppm=10.0, fc=C.FC, delay=(100, 400), seed=None):
        self.rng = np.random.default_rng(seed)
        self.snr_db, self.ppm, self.fc, self.delay = snr_db, ppm, fc, delay
        self.now = 0
        self.radios = {}
        self.gains = {}            # (tx_name, rx_name) -> complex gain
        self._tx = []              # active transmissions
        self._slot_delay = {}

    def add_radio(self, name, lo_offset=None):
        """New radio; random crystal offset within +/- ppm unless lo_offset (Hz) is given."""
        if lo_offset is None:
            lo_offset = self.rng.uniform(-self.ppm, self.ppm) * 1e-6 * self.fc
        r = SimRadio(self, name, lo_offset)
        self.radios[name] = r
        return r

    def set_gain(self, tx_name, rx_name, g):
        self.gains[(tx_name, rx_name)] = complex(g)

    def gain(self, tx_name, rx_name):
        key = (tx_name, rx_name)
        if key not in self.gains:          # default: unit magnitude, random phase
            self.gains[key] = np.exp(2j * np.pi * self.rng.random())
        return self.gains[key]

    def advance(self, n):
        self.now += int(n)
        self._tx = [t for t in self._tx if t['cyclic'] or t['start'] + len(t['x']) > self.now]

    # ---- used by SimRadio ----
    def _launch(self, radio, x, cyclic):
        if self.now not in self._slot_delay:
            self._slot_delay[self.now] = int(self.rng.integers(*self.delay))
        start = self.now + (0 if cyclic else self._slot_delay[self.now])
        self._tx.append(dict(radio=radio, x=np.asarray(x, complex), start=start, cyclic=cyclic))

    def _stop(self, radio):
        self._tx = [t for t in self._tx if t['radio'] is not radio]

    def _receive(self, radio, n):
        m = self.now + np.arange(n)                     # absolute sample times
        out = np.zeros(n, complex)
        for t in self._tx:
            src = t['radio']
            if src is radio:
                continue
            k = m - t['start']
            if t['cyclic']:
                ok = k >= 0
                k = k % len(t['x'])
            else:
                ok = (k >= 0) & (k < len(t['x']))
            if not ok.any():
                continue
            # the Tx LO moves the signal up by d_tx, the Rx LO moves it down by d_rx
            rot = np.exp(2j * np.pi * (src.lo_offset - radio.lo_offset) * m[ok] / C.FS)
            out[ok] += self.gain(src.name, radio.name) * t['x'][k[ok]] * rot
        p = 10 ** (-self.snr_db / 10)
        out += np.sqrt(p / 2) * (self.rng.standard_normal(n) + 1j * self.rng.standard_normal(n))
        return out


class SimRadio:
    fs = C.FS

    def __init__(self, air, name, lo_offset):
        self.air, self.name, self.lo_offset = air, name, lo_offset

    def tx(self, x, cyclic=False):
        if isinstance(x, (list, tuple)):              # TX1 + TX2 of one board: same LO, add up
            x = np.sum(np.stack([np.asarray(a, complex) for a in x]), axis=0)
        self.air._launch(self, x, cyclic)

    def tx_stop(self):
        self.air._stop(self)

    def rx(self, n):
        return self.air._receive(self, n)
