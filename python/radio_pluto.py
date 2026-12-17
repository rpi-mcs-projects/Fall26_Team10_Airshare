"""Radio end points: PlutoSDR / PlutoSDR+ through pyadi-iio (pip install pyadi-iio).

Same interface as radio_sim.SimRadio:
    radio.tx(x, cyclic=False)   x: 1-D array (TX1) or a list [TX1, TX2]
    radio.tx_stop()
    radio.rx(n) -> n complex samples (RX1)

TX and RX on one board run from the same crystal, so they share one LO offset.
Not yet tested on hardware.
"""
import numpy as np

import config as C


class PlutoRadio:
    fs = C.FS
    TX_SCALE = 2 ** 14 * 0.5      # DAC full scale, with 6 dB backoff
    RX_SCALE = 2 ** 11            # ADC full scale

    def __init__(self, uri='ip:192.168.2.1', fc=C.FC, rx_gain=30, tx_gain=-10,
                 n_rx=C.N_SYNC, two_tx=True, name=None):
        import adi                                    # only needed on hardware
        sdr = None
        if two_tx:
            try:
                sdr = adi.ad9361(uri=uri)             # PlutoSDR+ in 2R2T mode
                if sdr._ctrl.find_channel('voltage1', True) is None:
                    sdr = None                        # board is in 1R1T mode
            except Exception:
                sdr = None
        if sdr is None:
            sdr = adi.Pluto(uri=uri)                  # one RX and one TX channel
            two_tx = False
        sdr.sample_rate = int(C.FS)
        sdr.rx_lo = int(fc)
        sdr.tx_lo = int(fc)
        sdr.rx_rf_bandwidth = int(C.FS)
        sdr.tx_rf_bandwidth = int(C.FS)
        sdr.gain_control_mode_chan0 = 'manual'
        sdr.rx_hardwaregain_chan0 = rx_gain
        sdr.tx_hardwaregain_chan0 = tx_gain
        sdr.rx_enabled_channels = [0]
        sdr.tx_enabled_channels = [0, 1] if two_tx else [0]
        if two_tx:
            sdr.tx_hardwaregain_chan1 = tx_gain
        sdr.rx_buffer_size = int(n_rx)
        try:                                          # fewer stale buffers between reads
            sdr._rxadc.set_kernel_buffers_count(1)
        except Exception:
            pass
        self.sdr, self.two_tx, self.n_rx = sdr, two_tx, int(n_rx)
        self.name = name or uri

    def tx(self, x, cyclic=False):
        self.tx_stop()                                # a new buffer replaces the old one
        self.sdr.tx_cyclic_buffer = bool(cyclic)
        if isinstance(x, (list, tuple)):
            data = [np.asarray(a, complex) * self.TX_SCALE for a in x]
            if not self.two_tx:                       # one TX port: add them up
                data = np.sum(np.stack(data), axis=0)
        else:
            data = np.asarray(x, complex) * self.TX_SCALE
            if self.two_tx:
                data = [data, np.zeros_like(data)]
        self.sdr.tx(data)

    def tx_stop(self):
        try:
            self.sdr.tx_destroy_buffer()
        except Exception:
            pass

    def rx(self, n):
        if n > self.n_rx:
            raise ValueError(f'rx({n}) is longer than the buffer ({self.n_rx}); raise n_rx')
        self.sdr.rx()                                 # drop a possibly stale buffer
        r = np.asarray(self.sdr.rx())
        if r.ndim > 1:                                # some versions return [RX1, RX2]
            r = r[0]
        return r[:n] / self.RX_SCALE