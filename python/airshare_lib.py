"""AirShare shared library: the signal processing every node uses.
Pure numpy/scipy; no radio code, so it runs the same in simulation and on hardware."""
import numpy as np
from scipy.signal import lfilter

import config as C


# ---------------- modulation ----------------
BITS_PER_SYM = {'bpsk': 1, 'qpsk': 2}


def modulate(bits, mod='qpsk'):
    b = np.asarray(bits, dtype=int)
    if mod == 'bpsk':
        return (1 - 2 * b).astype(complex)
    b = b.reshape(-1, 2)
    return ((1 - 2 * b[:, 0]) + 1j * (1 - 2 * b[:, 1])) / np.sqrt(2)


def demodulate(sym, mod='qpsk'):
    sym = np.asarray(sym)
    if mod == 'bpsk':
        return (sym.real < 0).astype(int)
    return np.stack([sym.real < 0, sym.imag < 0], axis=1).reshape(-1).astype(int)


def preamble():
    """Known QPSK preamble, identical on every node."""
    rng = np.random.default_rng(C.PREAMBLE_SEED)
    return modulate(rng.integers(0, 2, 2 * C.N_PRE), 'qpsk')


def payload_bits(mod='qpsk', n_sym=C.N_PAYLOAD, seed=C.PAYLOAD_SEED):
    """Fixed payload, so the receiver knows what was sent and can count errors."""
    return np.random.default_rng(seed).integers(0, 2, n_sym * BITS_PER_SYM[mod])


# ---------------- tones and frequency shifts ----------------
def freq_shift(x, f0, fs=C.FS):
    """Multiply by exp(j 2 pi f0 n / fs): moves the spectrum by f0 Hz."""
    n = np.arange(len(x))
    return np.asarray(x) * np.exp(1j * 2 * np.pi * f0 * n / fs)


def tones(n):
    """Emitter signal: two tones at +/- F_TONE. Use n with an integer number of cycles
    (n * F_TONE / FS integer) if the buffer is repeated cyclically."""
    t = np.arange(n) / C.FS
    return C.TONE_AMP * (np.exp(-2j * np.pi * C.F_TONE * t) + np.exp(2j * np.pi * C.F_TONE * t))


def _peak(R, f, f0, bw):
    """Largest FFT bin within f0 +/- bw, refined with a parabola through 3 bins (log scale).
    Returns (frequency, peak-to-median power ratio in dB)."""
    idx = np.where(np.abs(f - f0) < bw)[0]
    k = idx[np.argmax(R[idx])]
    a, b, c = np.log(R[k - 1]), np.log(R[k]), np.log(R[k + 1])
    fp = f[k] + 0.5 * (a - c) / (a - 2 * b + c) * (f[1] - f[0])
    snr_db = 20 * np.log10(R[k] / np.median(R[idx]))
    return fp, snr_db


def estimate_lo(r, zp=8):
    """Estimate this node's LO offset from the emitter tones.
    A node whose LO is d Hz high sees both tones moved by -d, so d_hat = -(f1 + f2)/2.
    Returns (d_hat, spacing_hat, tone_snr_db); spacing should be 2*F_TONE."""
    r = np.asarray(r)
    N = len(r)
    R = np.abs(np.fft.fft(r * np.hanning(N), zp * N))
    f = np.fft.fftfreq(zp * N, 1 / C.FS)
    f1, s1 = _peak(R, f, -C.F_TONE, C.SEARCH_BW)
    f2, s2 = _peak(R, f, +C.F_TONE, C.SEARCH_BW)
    return -(f1 + f2) / 2, f2 - f1, min(s1, s2)


def notch_tones(r, q=50):
    """Remove the tones at +/- F_TONE (2nd-order notch, run forward and backward)."""
    w0 = 2 * np.pi * C.F_TONE / C.FS
    rho = 1 - np.pi * (C.F_TONE / q) / C.FS
    b = np.array([1, -2 * np.cos(w0), 1])
    a = np.array([1, -2 * rho * np.cos(w0), rho ** 2])
    b = b * a.sum() / b.sum()                       # unity gain at DC
    y = lfilter(b, a, r)
    return lfilter(b, a, y[::-1])[::-1]


# ---------------- frames ----------------
def frame_len(n_payload=C.N_PAYLOAD):
    return (C.N_PRE + n_payload) * C.SPS


def build_frame(bits, f_ch=0.0, mod='qpsk'):
    """Preamble + payload, rectangular pulses, moved to channel f_ch."""
    sym = np.concatenate([preamble(), modulate(bits, mod)])
    return freq_shift(np.repeat(sym, C.SPS), f_ch)


def matched_filter(r):
    """mf[i] = mean(r[i : i+SPS]): integrate-and-dump of a symbol starting at sample i.
    Also nulls the other data channels (they sit on multiples of RS)."""
    return np.convolve(r, np.ones(C.SPS) / C.SPS, mode='valid')


def frame_sync(mf, n_payload=C.N_PAYLOAD):
    """Find the preamble with a DIFFERENTIAL correlation (works with offsets up to
    +/- FS/(2 SPS) = 50 kHz). Returns (start, quality 0..1, offset estimate in Hz)."""
    pre = preamble()
    t = pre[1:] * np.conj(pre[:-1])                 # symbol-to-symbol phase steps
    u = mf[C.SPS:] * np.conj(mf[:-C.SPS])
    q = np.zeros((C.N_PRE - 2) * C.SPS + 1, complex)
    q[::C.SPS] = t
    metric = np.correlate(u, q, mode='valid')
    energy = np.correlate(np.abs(u), np.abs(q), mode='valid') + 1e-12
    n_start = len(mf) - (C.N_PRE + n_payload - 1) * C.SPS    # whole frame must fit
    if n_start <= 0:
        raise ValueError('receive buffer shorter than one frame')
    metric, energy = metric[:n_start], energy[:n_start]
    i = int(np.argmax(np.abs(metric)))
    df = np.angle(metric[i]) / (2 * np.pi * C.SPS / C.FS)
    return i, float(np.abs(metric[i]) / energy[i]), float(df)


def demod(r, f_ch=0.0, n_payload=C.N_PAYLOAD, mod='qpsk', rx_cfo_fix=False):
    """Receive one frame on channel f_ch. r must already be corrected for this node's
    own LO offset. rx_cfo_fix=True adds a classic receiver-side fix (offset estimated
    from the preamble and removed), for comparison with AirShare."""
    z = freq_shift(notch_tones(r), -f_ch)
    mf = matched_filter(z)
    start, quality, df = frame_sync(mf, n_payload)
    if rx_cfo_fix:
        mf = matched_filter(freq_shift(z, -df))
    y = mf[start + C.SPS * np.arange(C.N_PRE + n_payload)]
    pre = preamble()
    g = np.vdot(pre, y[:C.N_PRE]) / np.vdot(pre, pre)    # LS channel gain
    eq = y[C.N_PRE:] / g
    return dict(bits=demodulate(eq, mod), eq=eq, gain=g, start=start,
                sync_quality=quality, rx_cfo_hat=df)
