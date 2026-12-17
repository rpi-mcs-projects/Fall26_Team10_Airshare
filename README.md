# Software AirShare

**Shared-reference frequency synchronization for distributed coherent transmission on commodity SDRs**

ECSE 6560 Modern Communication Systems, Fall 2026, Rensselaer Polytechnic Institute.
Asad Ul Haq and Jade Gutman.

- Final report: [`report/AirShare_Final_Report.pdf`](report/AirShare_Final_Report.pdf)
- Presentation: [`slides/AirShare_Presentation.pdf`](slides/AirShare_Presentation.pdf)

---

## Purpose

Several radios that transmit at the same time and on the same frequency can do things one
radio cannot: beamform toward a receiver, act as one distributed MIMO transmitter, or give
the receiver sender diversity. The main obstacle is the **carrier frequency offset (CFO)**
between radios. Each radio builds its carrier from its own crystal, and crystals differ by
a few parts per million. At 435 MHz, 10 ppm is a 4.35 kHz offset, which turns the relative
phase of two transmitters through a full circle every 0.23 ms.

A receiver can remove the offset of one transmitter, because that is a single number it can
estimate from the preamble. When two or more transmitters overlap, each arrives with its own
offset, and one receiver-side correction cannot remove them all. The transmitters themselves
need a common frequency reference.

**AirShare** (Abari, Rahul, Katabi and Pant, IEEE INFOCOM 2015) provides that reference with
two tones broadcast by one emitter. Each node squares the tones in analog hardware, filters
out their beat, and uses it in place of its crystal at the PLL input. That works, but it
needs extra analog circuitry at every node and access to the PLL reference, which
commodity SDRs such as the PlutoSDR do not offer.

**This project moves AirShare into software**, so it runs on unmodified SDRs.

## Our approach

The emitter broadcasts two tones at ±150 kHz around the carrier. A node whose local
oscillator is `d` Hz high sees **both** tones shifted by the same amount, `−d`. The common
shift of the two tones is therefore exactly the node's own offset:

```
d_hat = −(f1_hat + f2_hat) / 2          consistency check: f2_hat − f1_hat = 300 kHz
```

Each node estimates `d_hat` once, from 33 ms of listening (Hann window, 8× zero-padded FFT,
parabolic interpolation around each tone peak). It then removes the offset digitally:

- a **transmitter** rotates its samples by `exp(−j2π·d_hat·n/fs)` before sending;
- a **receiver** rotates its samples by `exp(+j2π·d_hat·n/fs)` after receiving.

The local oscillator is never retuned. Once every node has corrected itself against the same
emitter, every link between any two nodes is corrected, and two transmitters on the same
frequency stay locked to each other at the receiver.

![Node-side processing: AirShare vs. this work](docs/figures/architecture.png)

| | AirShare (paper) | This work |
|---|---|---|
| Information used | tone difference (beat) | tone positions (common shift) |
| Correction | analog: beat drives the PLL | digital rotation at Tx and Rx |
| Node hardware | mixer, filters, PLL input | unmodified SDR |
| Integrity check | none needed | tone spacing and tone SNR |
| Emitter role | dedicated device | any node, switchable at run time |

The same Python code runs in simulation and on PlutoSDR+ boards. Nodes reach the radio only
through three calls, `tx(x, cyclic)`, `tx_stop()` and `rx(n)`, and one setting chooses the
simulated radio or the real one.

---

## Results

### Simulation

<p align="center">
  <img src="docs/figures/offset_cdf.png" width="48%" alt="CDF of the offset between two nodes">
  <img src="docs/figures/ber.png" width="48%" alt="BER of six links">
</p>

- **Offset between two nodes (left):** the median falls from 2.6 kHz with free-running
  crystals to 0.083 Hz after 33 ms of listening, and to 0.012 Hz after 131 ms. Listening
  longer keeps improving accuracy.
- **Bit error rate (right):** six links between three nodes on separate channels match
  QPSK theory with correction, and stay near 0.5 without it.

<p align="center">
  <img src="docs/figures/same_frequency.png" width="70%" alt="Two transmitters on one frequency">
</p>

- **Two transmitters on one frequency:** A and B send BPSK at the same time to C. Without
  correction, and with a receiver-side fix, the constellation smears into rings. With our
  correction it shows four fixed points, one per pair of transmitted bits.

The simulation has no phase noise, oscillator drift or sample-clock offset.

### Hardware (two PlutoSDR+ boards at 435 MHz)

Board 1 is the emitter, transmitter A and the receiver. Board 2 is transmitter B: it syncs to
the tones and sends a corrected carrier. Board 1 shows what it receives with B's correction
off and on.

<p align="center">
  <img src="HardwareResults/fig4.PNG" width="90%" alt="Hardware constellation, correction off and on">
</p>

- **Correction off:** B's carrier spins at about 4.4 kHz relative to board 1, so each of A's
  two points becomes a circle.
- **Correction on:** B's carrier stands still, and both circles collapse to fixed points.
  The points are shifted away from ±1 by the same amount because B's carrier, now
  stationary, adds one fixed vector to both.

More runs are in [`HardwareResults/`](HardwareResults) (`fig1.PNG` to `fig4.PNG`). The
terminal output of seven consecutive runs is in
[`HardwareResults/terminal_runs.png`](HardwareResults/terminal_runs.png):

- Board 2 found the tones in 6 of 7 runs and measured an offset of 4363–4417 Hz relative to
  board 1 (mean 4386 Hz, 10.08 ppm). The estimate rose a little with every run, which
  suggests the oscillators were drifting as they warmed up.
- In the one failed run the tone SNR was 12.5 dB, below the 15 dB threshold, so the node
  refused to apply a correction rather than apply a wrong one.
- The measured tone spacing was about 3 Hz short of 300 kHz, which matches board 2's sample
  clock running 10 ppm fast. Our correction does not remove this sample-clock error, so a
  data channel 300 kHz from the centre keeps a residual of about 3 Hz.

---

## Repository layout

```
python/
  config.py          shared parameters, and BACKEND = 'sim' or 'pluto'
  airshare_lib.py    signal processing: tones, offset estimator, notch, modulation,
                     framing, frame sync, demodulation (no radio code)
  radio_sim.py       simulated radios: SimAir (shared medium) and SimRadio
  radio_pluto.py     hardware radio: PlutoRadio (PlutoSDR / PlutoSDR+ through pyadi-iio)
  node.py            Node (emitter / transmitter / receiver, switchable) and make_radio()
  testbench.py       10 pass/fail tests and showcase figures, in simulation
  demo.py            short demo in simulation: emitter + 3 nodes, AirShare off vs on
  demo_pluto.py      the same demo on two PlutoSDR+ boards
  run_node.py        runs one node on one board, in a chosen role
  requirements.txt
matlab/
  airshare_showcase.m   MATLAB version of the main simulation scenarios (no toolboxes)
HardwareResults/        constellation plots and terminal output from the PlutoSDR+ runs
docs/figures/           figures used in this README (from the report)
docs/report_figures/    scripts that regenerate the report figures
report/                 final report (PDF)
slides/                 presentation (PDF)
```

---

## How to run

### Software versions

The code was developed and tested with the versions below. Newer versions should also work.

| Software | Version used |
|---|---|
| Python | 3.12 (Windows, radioconda) and 3.13 (Linux) |
| numpy / scipy / matplotlib | 2.5 / 1.18 / 3.11 |
| pyadi-iio (hardware only) | latest from pip, with libiio 0.25 (included in radioconda) |
| PlutoSDR+ firmware | board 1: v0.33 (vendor build), board 2: v0.37 (vendor build) |
| MATLAB | any recent release; no toolboxes needed |

**Hardware used:** two PlutoSDR+ boards (AD9361 transceiver) connected by USB to one
Windows laptop, with small antennas, at 435 MHz.

### 1. Simulation (any computer, no radios needed)

```bash
cd python
pip install -r requirements.txt
python testbench.py            # runs 10 tests and saves figures to python/figures/
python testbench.py --no-figs  # runs the tests only
python demo.py                 # emitter + 3 nodes, AirShare off vs on (saves demo.png)
```

Expected runtime on a laptop: `testbench.py` takes a few seconds (about 1 s for the tests
alone, about 3 s with figures), and `demo.py` about 2 s.

`testbench.py` should end with `10/10 tests passed`. Its figures are:

- `scene1_separate_frequencies.png`: three nodes on −300, 0 and +300 kHz, each decoding the
  other two, at several SNRs, with correction off and on;
- `scene2_same_frequency.png`: A and B send BPSK together on one frequency to C, with no
  correction, a receiver-side fix, and AirShare.

### 2. MATLAB (simulation only)

```matlab
cd matlab
airshare_showcase
```

It runs the same scenarios: the emitter tones, three nodes on separate frequencies,
two transmitters on one frequency, and the CDF of the offset between node pairs.

### 3. Hardware: two PlutoSDR+ boards on one computer

**What you need:** two PlutoSDR+ boards, both connected to the same computer by USB, with an
antenna on board 1's TX1, TX2 and RX1 and on board 2's TX1 and RX1. Place the boards within
about a metre of each other.

#### Step 1: install the software

The hardware code needs the libiio C library as well as the Python packages.

- **Windows (recommended):** install [radioconda](https://github.com/ryanvolz/radioconda),
  which includes GNU Radio and libiio. Open the **Radioconda Prompt** (not a regular
  terminal) and run:
  ```bash
  pip install -r requirements.txt pyadi-iio
  ```
- **Linux:**
  ```bash
  sudo apt install libiio0 libiio-utils
  pip install -r requirements.txt "pylibiio<1" pyadi-iio
  ```

If Python reports `Could not find libiio C library`, it is running in an environment
without libiio. On Windows, make sure you are in the Radioconda Prompt.

#### Step 2: give the second board its own IP address

Every Pluto starts at `192.168.2.1`, so two boards on one computer clash. Change the
address of **board 2** only:

1. Unplug board 1. Plug in board 2 alone.
2. Board 2 appears as a USB drive. Open `config.txt` on that drive.
3. In the `[NETWORK]` section, change the two address lines to:
   ```ini
   ipaddr = 192.168.3.1
   ipaddr_host = 192.168.3.10
   ```
4. Save the file, then **eject** the drive. The board applies the new address and restarts.
5. Plug board 1 back in. Both boards should now be listed:
   ```bash
   iio_info -s
   ```
   You should see one board at `192.168.2.1` (board 1) and one at `192.168.3.1` (board 2).

#### Step 3: put board 1 in two-channel (2R2T) mode

Board 1 uses two transmit channels at once (tones on TX1, data on TX2), so it must run in
2R2T mode. Board 2 needs only one channel; the code detects a one-channel board and adapts.

Log in to board 1 (password `analog`):

```bash
ssh root@192.168.2.1
```

Then run on the board:

```bash
fw_setenv attr_name compatible
fw_setenv attr_val ad9361
fw_setenv compatible ad9361
fw_setenv mode 2r2t
reboot
```

After it restarts, check from your computer that the second channel exists. The list should
include `voltage1` channels:

```bash
iio_attr -u ip:192.168.2.1 -c ad9361-phy
```

A Pluto creates a new SSH key at every boot, so after a reboot `ssh` may warn that the
host key has changed. Clear the old key with `ssh-keygen -R 192.168.2.1` and connect again.

#### Step 4: run the demo

Check the settings at the top of `python/demo_pluto.py`:

```python
URI_1 = 'ip:192.168.2.1'    # board 1: emitter, transmitter A, receiver
URI_2 = 'ip:192.168.3.1'    # board 2: transmitter B
FC = 435e6                  # carrier frequency
TX_GAIN_1 = -30             # board 1 transmit gain (dB)
RX_GAIN_2 = 30              # board 2 receive gain (dB); raise it if board 2 cannot find the tones
```

Then run:

```bash
cd python
python demo_pluto.py
```

The script prints board 2's measured offset, the tone SNR and spacing, and the frame quality
with correction off and on. It then plots board 1's constellation for both cases and saves it
as `demo_pluto.png`. You should see two circles with correction off and two fixed points with
correction on, as in the hardware figure above.

#### Running one node per board

`run_node.py` runs a single node on a single board, which is useful when each board has its
own computer:

```bash
python run_node.py --role emitter_rx --uri ip:192.168.2.1 --data --mod bpsk --ch 300e3
python run_node.py --role tx         --uri ip:192.168.3.1 --mod bpsk --seed 2 --ch 300e3
# add --no-correct to the second command to see the uncorrected case
```

Roles are `emitter`, `tx`, `rx` and `emitter_rx`. See `python run_node.py --help`.

#### Troubleshooting

| Message or symptom | Cause and fix |
|---|---|
| `tones not found (tone SNR ... dB, spacing ... kHz)` | The tones are too weak at board 2. Raise `RX_GAIN_2` (our runs used 55 dB), raise `TX_GAIN_1` slightly, or move the boards closer. Check the antennas are on board 1's TX1 and board 2's RX1. |
| `Could not find libiio C library` | Python cannot find libiio. Use the Radioconda Prompt on Windows, or install `libiio0` on Linux. |
| `iio_info -s` shows only one board | Both boards still use `192.168.2.1`. Repeat Step 2 for board 2. |
| Board 1 setup fails on its second channel | Board 1 is not in 2R2T mode. Repeat Step 3 and check for `voltage1`. |
| Board 2's mode keeps returning to 1R1T | Some Pluto+ firmware builds ignore the setting. This is fine: board 2 needs only one channel. |
| Board 1 shows only its own signal | Board 1 hears its own TX2 much more strongly than board 2. Lower `TX_GAIN_1`. |

**Notes:**
- Keep data away from 0 Hz, where the boards' own DC and LO leakage sit; the demo uses a
  channel at 300 kHz.
- The default carrier, 435 MHz, is in the US 70 cm amateur band. Use a frequency you are
  permitted to transmit on.

### 4. Reproducing the report figures

| Report figure | What it shows | How to reproduce | Runtime |
|---|---|---|---|
| Figure 1 | Node-side processing, AirShare vs. this work | `python docs/report_figures/make_architecture.py` | < 5 s |
| Figure 2 | CDF of the offset between two nodes (500 pairs, 3 listening windows) | `python docs/report_figures/make_report_figures.py` | about 1.5 min (all figures) |
| Figure 3 | BER of six links on separate channels | same script (see note below) | |
| Figure 4 | Two transmitters on one frequency | same script | |
| Figure 5 | Terminal output of the hardware runs | `python python/demo_pluto.py` on two boards (Hardware Step 4) | about 10 s per run |
| Figure 6 | Hardware constellation, correction off and on | `python python/demo_pluto.py`, saved as `demo_pluto.png` | about 10 s per run |

Run the figure scripts from inside `docs/report_figures/`; they write PDFs to a `fig/`
folder there. Note on Figure 3: the script plots BER values stored from an earlier full
simulation run (73,728 bits per point). The same experiment can be rerun with
`testbench.py`, whose `scene1_separate_frequencies.png` shows the links with correction off
and on. Seeds are fixed in `python/config.py` (`PREAMBLE_SEED`, `PAYLOAD_SEED`) and in the
scripts, so the simulation results repeat exactly.

---

## Key parameters

| Parameter | Value |
|---|---|
| Sample rate / symbol rate | 1 MS/s / 100 kSym/s (10 samples per symbol) |
| Emitter tones | ±150 kHz, amplitude 0.25 each |
| Listening window | 32768 samples (33 ms) |
| Estimator | Hann window, 8× zero-padded FFT, ±50 kHz search per tone, parabolic interpolation |
| Largest correctable offset | ±50 kHz (115 ppm at 435 MHz), set by `SEARCH_BW` in `config.py` |
| Sync checks | tone spacing within 100 Hz of 300 kHz; tone peaks at least 15 dB above the noise |
| Frame | 64-symbol QPSK preamble + 1024 payload symbols (10.88 ms) |
| Data channels | −300, 0, +300 kHz |
| Carrier / crystal tolerance (simulation) | 435 MHz / ±10 ppm |

## Reference

O. Abari, H. Rahul, D. Katabi and M. Pant, "AirShare: Distributed Coherent Transmission
Made Seamless," in *Proc. IEEE INFOCOM*, 2015.
