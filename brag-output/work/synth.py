"""Soundtrack for the TouchFlex brag video. Stdlib only.
120 BPM, A minor. Every event sits on the beat grid counted from frame 0 (beat = 0.5 s)."""
import math, random, wave, array, sys

SR = 44100
DUR = 21.0
N = int(SR * DUR)
BEAT = 0.5
random.seed(7)
L = array.array('f', [0.0]) * N
R = array.array('f', [0.0]) * N
kick_env = array.array('f', [0.0]) * N   # for sidechain ducking
KL = array.array('f', [0.0]) * N; KR = array.array('f', [0.0]) * N   # kick bus, kept out of the ducking

def hz(m): return 440.0 * 2 ** ((m - 69) / 12)
A2, C3, E3, F2, G2 = 45, 48, 52, 41, 43
CH = {'Am': [57, 60, 64], 'F': [53, 57, 60], 'C': [48, 52, 55], 'G': [55, 59, 62]}
ROOT = {'Am': 45, 'F': 41, 'C': 48, 'G': 43}
# (start, end, chord)
SECTIONS = [(0, 2, 'Am'), (2, 4, 'F'), (4, 6, 'C'), (6, 8, 'G'), (8, 10, 'Am'), (10, 12, 'F'), (12, 14, 'C'),
            (14, 16, 'G'), (16, 17, 'F'), (17, 18, 'G'), (18, 21, 'Am')]
def chord_at(t):
    for a, b, c in SECTIONS:
        if a <= t < b: return c
    return 'Am'

def add(buf_l, buf_r, start, samples, gain=1.0, pan=0.0):
    i0 = int(start * SR)
    gl, gr = gain * math.sqrt((1 - pan) / 2) * 1.414, gain * math.sqrt((1 + pan) / 2) * 1.414
    for k, v in enumerate(samples):
        i = i0 + k
        if i < 0: continue
        if i >= N: break
        buf_l[i] += v * gl; buf_r[i] += v * gr

# ---------- voices ----------
def kick(t, gain=0.9):
    n = int(0.32 * SR); out = []; ph = 0.0
    for k in range(n):
        x = k / SR
        f = 46 + 90 * math.exp(-x * 28)
        ph += 2 * math.pi * f / SR
        env = math.exp(-x * 9)
        out.append(math.sin(ph) * env + (0.25 * math.exp(-x * 180) * math.sin(ph * 3)))
    add(KL, KR, t, out, gain)
    i0 = int(t * SR)
    for k in range(int(0.35 * SR)):
        if i0 + k < N: kick_env[i0 + k] = max(kick_env[i0 + k], math.exp(-k / SR * 9))

def hat(t, gain=0.07, pan=0.25):
    n = int(0.05 * SR); out = []; prev = 0.0
    for k in range(n):
        w = random.uniform(-1, 1); hp = w - prev; prev = w
        out.append(hp * math.exp(-k / SR * 90))
    add(L, R, t, out, gain, pan)

def snare(t, gain=0.16):
    n = int(0.22 * SR); out = []; lp = 0.0
    for k in range(n):
        x = k / SR; w = random.uniform(-1, 1); lp += 0.35 * (w - lp)
        body = math.sin(2 * math.pi * hz(57) * x) * math.exp(-x * 30) * 0.5
        out.append((w - lp) * math.exp(-x * 22) + body)
    add(L, R, t, out, gain)

def bass(t, midi, length, gain=0.32):
    n = int(length * SR); out = []; f = hz(midi); lp = 0.0
    for k in range(n):
        x = k / SR
        saw = sum(math.sin(2 * math.pi * f * h * x) / h for h in (1, 2, 3, 4))
        lp += 0.12 * (saw - lp)
        env = min(1, x / 0.006) * math.exp(-x * 5) * (1 - max(0, (x - length + 0.03) / 0.03))
        out.append((0.7 * math.sin(2 * math.pi * f * x) + 0.45 * lp) * env)
    add(L, R, t, out, gain)

def pluck(t, midi, gain=0.12, pan=0.0, decay=0.996):
    f = hz(midi); p = max(2, int(SR / f)); buf = [random.uniform(-1, 1) for _ in range(p)]
    n = int(0.45 * SR); out = []
    for k in range(n):
        v = buf[k % p]; nv = decay * 0.5 * (v + buf[(k + 1) % p]); buf[k % p] = nv; out.append(v)
    add(L, R, t, out, gain, pan)

def pad(a, b, midis, gain=0.05):
    n = int((b - a) * SR); outl = []; outr = []; lp1 = lp2 = 0.0
    fs = [(hz(m) * d) for m in midis for d in (0.997, 1.003)]
    phs = [random.random() for _ in fs]
    for k in range(n):
        x = k / SR; sl = sr = 0.0
        for j, f in enumerate(fs):
            ph = (phs[j] + f * x) % 1.0; s = 2 * ph - 1
            if j % 2: sr += s
            else: sl += s
        lp1 += 0.03 * (sl - lp1); lp2 += 0.03 * (sr - lp2)
        env = min(1, x / 0.35) * min(1, (b - a - x) / 0.25)
        outl.append(lp1 * env); outr.append(lp2 * env)
    i0 = int(a * SR)
    for k in range(n):
        if i0 + k < N: L[i0 + k] += outl[k] * gain; R[i0 + k] += outr[k] * gain

def swoosh(end, length=0.3, gain=0.10, up=True):
    n = int(length * SR); out = []; lp = 0.0
    for k in range(n):
        x = k / n; a = 0.01 + 0.25 * (x if up else 1 - x) ** 2
        w = random.uniform(-1, 1); lp += a * (w - lp)
        out.append(lp * math.sin(math.pi * x) ** 1.5)
    add(L, R, end - length, out, gain)

def blip(t, midi, gain=0.10, length=0.09, pan=0.0):
    n = int(length * SR); f = hz(midi)
    out = [math.sin(2 * math.pi * f * k / SR) * math.exp(-k / SR * 45) for k in range(n)]
    add(L, R, t, out, gain, pan)

def thunk(t, gain=0.28):
    n = int(0.16 * SR); out = []; ph = 0.0
    for k in range(n):
        x = k / SR; f = hz(57) * (1 + 0.6 * math.exp(-x * 60)); ph += 2 * math.pi * f / SR
        out.append(math.sin(ph) * math.exp(-x * 26))
    add(L, R, t, out, gain)

def bell(t, midi, gain=0.10, pan=0.0):
    n = int(1.6 * SR); f = hz(midi); out = []
    for k in range(n):
        x = k / SR
        out.append((math.sin(2 * math.pi * f * x) + 0.35 * math.sin(2 * math.pi * f * 2.0 * x) * math.exp(-x * 4)
                    + 0.12 * math.sin(2 * math.pi * f * 3.01 * x) * math.exp(-x * 8)) * math.exp(-x * 2.6) * min(1, x / 0.003))
    add(L, R, t, out, gain, pan)

# ---------- arrangement ----------
beats = [i * BEAT for i in range(int(DUR / BEAT))]
for b in beats:
    if b < 18.0: kick(b, 0.85 if b >= 3 else 0.75)
kick(18.0, 1.0)
for b in beats:
    if b < 18.0: hat(b + 0.25, 0.05 if b < 3 else 0.065, 0.3)
    if 6 <= b < 18 and int(b / BEAT) % 4 == 3: hat(b + 0.375, 0.035, -0.3)
for k in range(3, 18, 1):                      # backbeat on beats 2 and 4 from the reveal on
    snare(k + 0.5, 0.13)
for a, b, c in SECTIONS:                       # bass on 8ths, root of each chord
    if a >= 18:
        bass(18.0, ROOT[c], 2.4, 0.34); continue
    t = a
    while t < b - 1e-6:
        bass(t, ROOT[c] + (12 if int(t / 0.25) % 4 == 3 else 0), 0.22, 0.26); t += 0.25
for a, b, c in SECTIONS:                       # pad, enters on the reveal
    if b <= 3: continue
    pad(max(a, 3.0), b + (0.0 if b < 21 else 0), CH[c], 0.035 if a < 18 else 0.045)
ARP = [0, 1, 2, 1, 0, 2, 1, 2]
t = 0.0; step = 0
while t < 20.5:
    c = CH[chord_at(t)]
    if t < 18 or step % 2 == 0:
        oct_ = 12 if (step // 8) % 2 else 0
        g = 0.07 if t < 3 else 0.085
        if t >= 18: g *= max(0.0, 1 - (t - 18) / 2.6)
        pluck(t, c[ARP[step % 8]] + oct_, g, -0.35 if step % 2 else 0.35)
    t += 0.125; step += 1

# SFX, all A-minor pitches, all on the grid
for cut in (1.0, 2.0):          swoosh(cut, 0.25, 0.06)
for cut in (3.0, 6.0, 10.0, 14.0, 17.0): swoosh(cut, 0.375, 0.09)
blip(7.5, 81, 0.09)                                 # click on YouTube (A5)
blip(11.0, 76, 0.08); blip(11.0625, 81, 0.05)       # grab Reload (E5→A5)
thunk(12.5, 0.24); blip(12.5, 69, 0.06)             # drop onto the bar
blip(15.0, 76, 0.06, pan=-0.3); blip(15.5, 81, 0.06, pan=0.3)   # live cards light up
for i, m in enumerate((69, 72, 76, 81)):            # Update Touch Bar: Am arpeggio chime
    bell(17.5 + i * 0.0625, m + 12, 0.055, pan=(-0.3 + 0.2 * i))
swoosh(18.0, 0.5, 0.07)

# ---------- mix ----------
peak = 0.0
outL = array.array('f', [0.0]) * N; outR = array.array('f', [0.0]) * N
# sidechain: the music bus ducks under each kick, then the kick sits on top
for i in range(N):
    fade = 1.0 if i / SR < DUR - 1.2 else max(0.0, (DUR - i / SR) / 1.2)
    d = 1 - 0.4 * kick_env[i]
    l = math.tanh((L[i] * d + KL[i]) * 1.1) * fade; r = math.tanh((R[i] * d + KR[i]) * 1.1) * fade
    outL[i] = l; outR[i] = r; peak = max(peak, abs(l), abs(r))
g = 0.89 / peak
frames = array.array('h', [0]) * (2 * N)
for i in range(N):
    frames[2 * i] = int(outL[i] * g * 32767); frames[2 * i + 1] = int(outR[i] * g * 32767)
with wave.open(sys.argv[1] if len(sys.argv) > 1 else 'music.wav', 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(frames.tobytes())
print('peak', peak, 'gain', g)
