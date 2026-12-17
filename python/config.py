"""Shared parameters. Every node (and the emitter) must use the same values."""

FS = 1e6               # sample rate (Hz)
RS = 100e3             # symbol rate (Sym/s)
SPS = int(FS // RS)    # samples per symbol (10)

F_TONE = 150e3         # emitter tones at +/- F_TONE (spacing 300 kHz)
TONE_AMP = 0.25        # amplitude of each tone
SEARCH_BW = 50e3       # each tone is searched within +/- SEARCH_BW of its nominal frequency
N_SYNC = 32768         # samples a node listens to before estimating its offset
MIN_TONE_SNR_DB = 15   # below this the tones are considered missing (sync fails)

N_PRE = 64             # preamble symbols
PREAMBLE_SEED = 2026   # same preamble everywhere
PAYLOAD_SEED = 7       # fixed payload, so a receiver can count bit errors
N_PAYLOAD = 1024       # payload symbols per frame

# Data channels (Hz from the carrier). Multiples of RS, so an integrate-and-dump
# receiver rejects the other channels; kept clear of the tones at +/-150 kHz.
CHANNELS = (-300e3, 300e3, 0.0)

FC = 435e6             # default carrier (Hz)

# Which radio end points to use: 'sim' (laptop, radio_sim.py) or 'pluto' (radio_pluto.py)
BACKEND = 'sim'
