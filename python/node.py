"""AirShare node. Every node can act as the emitter, a transmitter or a receiver,
and can switch roles at run time.

    radio = make_radio('sim', air=air, name='A')       # or make_radio('pluto', uri=...)
    node  = Node(radio, 'A', f_ch=-300e3)
    node.become_emitter()      # broadcast the tones (its LO becomes the reference)
    node.become_node()         # stop the tones
    node.sync()                # estimate own LO offset from the emitter tones
    node.send(bits)            # transmitter: pre-corrected frame on f_ch
    node.receive(f_ch)         # receiver: corrected reception of a frame on f_ch
"""
import config as C
import airshare_lib as al


def make_radio(backend=C.BACKEND, **kw):
    """Pick the end points. 'sim': kw = air, name (and optionally lo_offset).
    'pluto': kw = uri, fc, rx_gain, tx_gain, ... (see radio_pluto.PlutoRadio)."""
    if backend == 'sim':
        air = kw.pop('air')
        return air.add_radio(kw.pop('name'), kw.pop('lo_offset', None))
    if backend == 'pluto':
        from radio_pluto import PlutoRadio            # pyadi-iio only needed here
        return PlutoRadio(**kw)
    raise ValueError(f'unknown backend {backend!r}')


class SyncError(RuntimeError):
    pass


class Node:
    def __init__(self, radio, name='node', f_ch=0.0, mod='qpsk'):
        self.radio, self.name, self.f_ch, self.mod = radio, name, f_ch, mod
        self.role = 'node'
        self.lo_hat = 0.0          # estimated own LO offset (Hz), relative to the emitter
        self.correct = True        # False: behave like a radio without AirShare
        self.last_sync = None

    # ---------------- roles ----------------
    def become_emitter(self, data_bits=None):
        """Broadcast the tones on TX1 (cyclic). With data_bits, also send a data frame
        on TX2 (2-board demo). The emitter's LO is the reference, so lo_hat = 0."""
        self.role, self.lo_hat = 'emitter', 0.0
        if data_bits is None:
            # 32000 samples hold a whole number of tone cycles: the loop is seamless
            self.radio.tx(al.tones(32000), cyclic=True)
        else:
            frame = al.build_frame(data_bits, self.f_ch, self.mod)
            self.radio.tx([al.tones(len(frame)), frame], cyclic=True)

    def become_node(self):
        self.radio.tx_stop()
        self.role = 'node'

    # ---------------- AirShare ----------------
    def sync(self, n=C.N_SYNC):
        """Listen to the emitter tones and estimate this node's LO offset.
        On hardware, stop this node's own transmission first (it would mask the tones)."""
        if self.role == 'emitter':
            self.lo_hat = 0.0
            return self.lo_hat
        d_hat, spacing, snr_db = al.estimate_lo(self.radio.rx(n))
        self.last_sync = dict(lo_hat=d_hat, spacing=spacing, tone_snr_db=snr_db)
        if snr_db < C.MIN_TONE_SNR_DB or abs(spacing - 2 * C.F_TONE) > 100:
            raise SyncError(f'{self.name}: tones not found (tone SNR {snr_db:.1f} dB, '
                            f'spacing {spacing / 1e3:.2f} kHz)')
        self.lo_hat = d_hat
        return d_hat

    # ---------------- transmitter ----------------
    def send(self, bits, cyclic=False, f_ch=None):
        """Transmit one frame; with correction on, the own LO offset is removed first."""
        f_ch = self.f_ch if f_ch is None else f_ch
        x = al.build_frame(bits, f_ch, self.mod)
        if self.correct:
            x = al.freq_shift(x, -self.lo_hat)
        self.radio.tx(x, cyclic=cyclic)

    # ---------------- receiver ----------------
    def receive(self, f_ch, n=None, n_payload=C.N_PAYLOAD, mod=None, rx_cfo_fix=False):
        """Receive and decode one frame on channel f_ch. The default window is two frames
        long, so it always holds a whole frame when the transmitter repeats it."""
        n = n or 2 * al.frame_len(n_payload) + 1000
        r = self.radio.rx(n)
        if self.correct:
            r = al.freq_shift(r, self.lo_hat)          # undo own LO offset
        return al.demod(r, f_ch, n_payload, mod or self.mod, rx_cfo_fix)
