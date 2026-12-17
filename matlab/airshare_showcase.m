%% AirShare showcase - simple MATLAB simulation
% Asad Ul Haq, Jade Gutman - ECSE 6560
%
% An emitter broadcasts two tones. Every node estimates its own LO offset from
% where the tones land in its spectrum, and removes it (Tx: before sending,
% Rx: after receiving).
%
% Simplifying assumptions: the tones are sent in a sync window before the data,
% symbol timing is known, channels are flat, LO offsets are constant (no phase noise).

clear; clc; close all; rng(1);

%% 0. Parameters
fs       = 1e6;          % sample rate (Hz)
rs       = 100e3;        % symbol rate (Sym/s)
sps      = fs/rs;        % samples per symbol (10)
f_tone   = 150e3;        % emitter tones at +/- f_tone (spacing 300 kHz)
A_tone   = 0.25;         % tone amplitude
n_sync   = 32768;        % samples each node listens to the tones
n_pre    = 64;           % known preamble symbols
n_data   = 1000;         % data symbols
fc       = 435e6;        % carrier frequency (Hz)
ppm      = 10;           % crystal tolerance (+/- ppm)
snr_list = [-5 0 10];    % SNR per sample (dB) for Section 2

%% 1. Emitter: two tones
t_sync = (0:n_sync-1).'/fs;
tones  = A_tone*(exp(-1j*2*pi*f_tone*t_sync) + exp(1j*2*pi*f_tone*t_sync));

% What a node with a +3 kHz LO offset sees: both tones moved DOWN by 3 kHz
d_demo = 3e3;
r_demo = freq_shift(tones, -d_demo, fs);
nfft = 8*n_sync;
f = ((0:nfft-1).' - nfft/2)*fs/nfft;
S_emit = 20*log10(abs(fftshift(fft(tones,  nfft)))/n_sync + 1e-12);
S_node = 20*log10(abs(fftshift(fft(r_demo, nfft)))/n_sync + 1e-12);
figure('Name', 'Emitter tones', 'Position', [100 100 900 300]);
for s = [-1 1]
    subplot(1, 2, (s+3)/2);
    plot(f/1e3, S_emit, f/1e3, S_node, 'LineWidth', 1.2); grid on;
    xlim(s*f_tone/1e3 + [-8 8]); ylim([-60 0]);
    xlabel('Frequency (kHz)'); ylabel('dB');
    title(sprintf('Tone at %+d kHz', s*f_tone/1e3));
end
legend('Sent by emitter', 'Seen by node (+3 kHz LO offset)', 'Location', 'south');
fprintf('Demo node: true offset %.1f Hz, estimated %.2f Hz\n', d_demo, estimate_lo(r_demo, fs, f_tone));

%% 2. Three nodes on separate frequencies, each receiving the other two
% Channels spaced by 3*rs, so with aligned symbols the integrate-and-dump receiver
% rejects the other channels completely.
K    = 3;
f_ch = [-300e3; 0; 300e3];               % node k transmits on f_ch(k)
pre  = qpsk(randi([0 1], 2*n_pre, 1));   % known preamble (same for all nodes)

figure('Name', 'Separate frequencies', 'Position', [100 100 600 800]);
for s = 1:numel(snr_list)
    snr = snr_list(s);
    [d, d_hat] = make_nodes(K, ppm, fc, tones, fs, f_tone, snr);
    h = exp(1j*2*pi*rand(K, K));          % h(j,k): channel phase from node k to node j

    % data for each node
    bits = randi([0 1], 2*n_data, K);
    x = zeros((n_pre + n_data)*sps, K);
    t = (0:size(x, 1)-1).'/fs;
    for k = 1:K
        x(:, k) = repelem([pre; qpsk(bits(:, k))], sps) .* exp(1j*2*pi*f_ch(k)*t);
    end

    for c = 1:2                           % c = 1: correction off, c = 2: AirShare on
        corr = (c == 2) * d_hat;          % each node's own correction
        eq_all = []; err = 0; nb = 0;
        for j = 1:K                       % receiving node
            r = 0;
            for k = [1:j-1, j+1:K]        % every other node transmits
                xk = freq_shift(x(:, k), -corr(k), fs);         % Tx pre-correction
                r  = r + h(j, k) * freq_shift(xk, d(k) - d(j), fs); % LO offsets
            end
            r = add_awgn(r, snr);
            r = freq_shift(r, corr(j), fs);                       % Rx correction
            for k = [1:j-1, j+1:K]        % decode each link
                y  = int_dump(freq_shift(r, -f_ch(k), fs), sps);
                g  = (pre' * y(1:n_pre)) / (pre' * pre);           % preamble LS gain
                eq = y(n_pre+1:end) / g;
                err = err + sum(qpsk_bits(eq) ~= bits(:, k)); nb = nb + 2*n_data;
                eq_all = [eq_all; eq]; %#ok<AGROW>
            end
        end
        subplot(numel(snr_list), 2, 2*(s-1) + c);
        plot(real(eq_all), imag(eq_all), '.', 'MarkerSize', 3);
        axis equal; grid on; xlim([-2 2]); ylim([-2 2]);
        names = {'Correction off', 'AirShare on'};
        title(sprintf('%s, SNR %d dB, BER %.3f', names{c}, snr, err/nb));
    end
end

%% 3. Two nodes transmit BPSK at the same time on the SAME frequency
% Nodes A and B send to node C. Unequal gains (1 and 0.5) keep the 4 points apart.
snr = 15;
[d, d_hat] = make_nodes(3, ppm, fc, tones, fs, f_tone, snr);   % A, B, C
h  = [1; 0.5] .* exp(1j*2*pi*rand(2, 1));
s1 = 2*randi([0 1], n_data, 1) - 1;
s2 = 2*randi([0 1], n_data, 1) - 1;
xA = repelem(s1, sps);  xB = repelem(s2, sps);

modes = {'No correction', 'Receiver-side fix (best case)', 'AirShare'};
c_tx = {[0; 0], [0; 0], d_hat(1:2)};
c_rx = {0, d(3) - mean(d(1:2)), d_hat(3)};     % best Rx fix: remove the AVERAGE offset
combo = (s1 > 0) + 2*(s2 > 0);                 % 0..3, which (s1, s2) pair was sent
figure('Name', 'Same frequency', 'Position', [100 100 1000 340]);
for m = 1:3
    r = h(1) * freq_shift(freq_shift(xA, -c_tx{m}(1), fs), d(1) - d(3), fs) ...
      + h(2) * freq_shift(freq_shift(xB, -c_tx{m}(2), fs), d(2) - d(3), fs);
    r = freq_shift(add_awgn(r, snr), c_rx{m}, fs);
    y = int_dump(r, sps);
    subplot(1, 3, m); hold on;
    for v = 0:3
        plot(real(y(combo == v)), imag(y(combo == v)), '.', 'MarkerSize', 5);
    end
    axis equal; grid on; xlim([-2 2]); ylim([-2 2]);
    xlabel('I'); ylabel('Q'); title(modes{m});
end
legend('(-1,-1)', '(+1,-1)', '(-1,+1)', '(+1,+1)', 'Location', 'southoutside', 'Orientation', 'horizontal');

%% 4. CDF of the CFO between pairs of nodes (like Fig. 5 of the paper)
N_TR = 500; snr = 10;
cfo_off = zeros(N_TR, 1); cfo_on = zeros(N_TR, 1);
for i = 1:N_TR
    [d, d_hat] = make_nodes(2, ppm, fc, tones, fs, f_tone, snr);
    cfo_off(i) = abs(d(1) - d(2));                            % local crystals
    cfo_on(i)  = abs((d(1) - d_hat(1)) - (d(2) - d_hat(2)));  % after AirShare
end
p = (1:N_TR).'/N_TR;
figure('Name', 'CFO CDF', 'Position', [100 100 900 330]);
subplot(1, 2, 1); plot(sort(cfo_off), p, 'LineWidth', 2); grid on;
xlabel('CFO (Hz)'); ylabel('CDF'); title('(a) Local crystals');
subplot(1, 2, 2); plot(sort(cfo_on), p, 'LineWidth', 2); grid on;
xlabel('CFO (Hz)'); ylabel('CDF'); title('(b) AirShare (note the x-axis scale)');
fprintf('Pairwise CFO, local crystals: median %.0f Hz, 95th %.0f Hz\n', median(cfo_off), prctile95(cfo_off));
fprintf('Pairwise CFO, AirShare:       median %.3f Hz, 95th %.3f Hz\n', median(cfo_on), prctile95(cfo_on));


%% ================================ Functions =================================
function y = freq_shift(x, f0, fs)
% multiply by exp(j 2 pi f0 n / fs): moves the spectrum by f0
n = (0:numel(x)-1).';
y = x(:) .* exp(1j*2*pi*f0*n/fs);
end

function y = add_awgn(x, snr_db)
% complex white noise, power 10^(-snr/10) relative to unit signal power
p = 10^(-snr_db/10);
y = x(:) + sqrt(p/2)*(randn(numel(x), 1) + 1j*randn(numel(x), 1));
end

function s = qpsk(bits)
b = reshape(bits(:), 2, []).';
s = ((1 - 2*b(:, 1)) + 1j*(1 - 2*b(:, 2))) / sqrt(2);
end

function bits = qpsk_bits(s)
bits = double(reshape([real(s(:)) < 0, imag(s(:)) < 0].', [], 1));
end

function y = int_dump(r, sps)
% average each symbol's samples (matched filter for rectangular pulses)
y = mean(reshape(r(:), sps, []), 1).';
end

function [d, d_hat] = make_nodes(K, ppm, fc, tones, fs, f_tone, snr)
% K nodes with random crystal offsets; each listens to the tones and estimates its own
d = (2*rand(K, 1) - 1) * ppm*1e-6 * fc;      % true LO offsets (emitter = 0)
d_hat = zeros(K, 1);
for k = 1:K
    r = add_awgn(freq_shift(tones, -d(k), fs) * exp(1j*2*pi*rand), snr);
    d_hat(k) = estimate_lo(r, fs, f_tone);
end
end

function d_hat = estimate_lo(r, fs, f_tone)
% A node with LO offset d sees both tones moved by -d, so d_hat = -(f1 + f2)/2
N = numel(r); nfft = 8*N;
w = 0.5 - 0.5*cos(2*pi*(0:N-1).'/(N-1));     % Hann window
R = abs(fft(r(:).*w, nfft));
f = (0:nfft-1).'*fs/nfft;  f(f >= fs/2) = f(f >= fs/2) - fs;
f1 = peak_freq(R, f, -f_tone, 50e3);
f2 = peak_freq(R, f,  f_tone, 50e3);
d_hat = -(f1 + f2)/2;
end

function fp = peak_freq(R, f, f0, bw)
% largest FFT bin within f0 +/- bw, refined by a parabola through 3 bins
idx = find(abs(f - f0) < bw);
[~, i] = max(R(idx));  k = idx(i);
a = log(R(k-1)); b = log(R(k)); c = log(R(k+1));
fp = f(k) + 0.5*(a - c)/(a - 2*b + c) * (f(2) - f(1));
end

function q = prctile95(x)
% 95th percentile without the Statistics Toolbox
x = sort(x(:));
q = x(ceil(0.95*numel(x)));
end
