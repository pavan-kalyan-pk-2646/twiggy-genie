"""Synthesises every sound effect and the ambient bed. Nothing is sampled, so nothing needs a licence.

    pip install numpy scipy imageio-ffmpeg
    python sound.py ../frontend/public/audio
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, sosfilt

R = 44100
rng = np.random.default_rng(7)
out = Path(sys.argv[1])


def t(s): return np.arange(int(s * R)) / R
def noise(s): return rng.standard_normal(int(s * R))
def band(x, lo, hi, order=2): return sosfilt(butter(order, [lo, hi], "band", fs=R, output="sos"), x)
def low(x, f, order=2): return sosfilt(butter(order, f, "low", fs=R, output="sos"), x)
def env(n, *points):
    """Piecewise-linear envelope from (seconds, level) points, squared for a natural decay."""
    x, y = zip(*points)
    return np.interp(np.arange(n) / R, x, y) ** 2


def sweep(n, f0, f1, curve=1.0):
    k = np.linspace(0, 1, n) ** curve
    return np.sin(2 * np.pi * np.cumsum(f0 * (f1 / f0) ** k) / R)


def filtered_sweep(s, f0, f1, width=0.5, curve=1.0):
    """Noise through a moving band, built from overlapping windows."""
    n = int(s * R); x = noise(s); y = np.zeros(n); w = 4096; h = w // 2; win = np.hanning(w)
    f = np.fft.rfftfreq(w, 1 / R)
    for i in range(0, n - w, h):
        c = f0 * (f1 / f0) ** ((i / n) ** curve)
        g = np.exp(-(np.log2(np.maximum(f, 1) / c) / width) ** 2)
        y[i:i + w] += np.fft.irfft(np.fft.rfft(x[i:i + w] * win) * g)
    return y / (np.abs(y).max() + 1e-9)


def hall(x, seconds=2.6, wet=0.35):
    """A stone hall: decaying noise, darker as it fades, slightly different in each ear."""
    n = int(seconds * R); k = np.arange(n) / R; chans = []
    for _ in range(2):
        ir = low(rng.standard_normal(n), 5200) * np.exp(-k * 6.9 / seconds)
        ir[: int(0.012 * R)] = 0
        ir /= np.sqrt((ir ** 2).sum())
        chans.append(np.pad(x, (0, n)) * (1 - wet) + fftconvolve(np.pad(x, (0, 1)), ir) * wet)
    return np.stack(chans, 1)


def bell(f, s, bright=1.0):
    k = t(s)
    return sum(a * np.sin(2 * np.pi * f * m * k) * np.exp(-k * d) for m, a, d in [(1, 1, 2.2), (2.01, .5 * bright, 3.2), (2.76, .35 * bright, 4.5), (5.4, .18 * bright, 7), (8.9, .08 * bright, 11)])


def at(buf, x, when, gain=1.0):
    i = int(when * R); j = min(len(buf), i + len(x)); buf[i:j] += x[: j - i] * gain


def save(name, x, peak, rate="80k", loop=False):
    if x.ndim == 1: x = np.stack([x, x], 1)
    if not loop:  # no clicks at either end
        f = int(.004 * R); x[:f] *= np.linspace(0, 1, f)[:, None]; g = int(.25 * R); x[-g:] *= np.linspace(1, 0, g)[:, None] ** 2
    x = x / np.abs(x).max() * peak
    with tempfile.TemporaryDirectory() as d:
        w = Path(d) / "x.wav"; wavfile.write(w, R, (x * 32767).astype(np.int16))
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-i", str(w), "-b:a", rate, str(out / f"{name}.mp3")], check=True)
    print(name, f"{len(x) / R:.1f}s", (out / f"{name}.mp3").stat().st_size // 1024, "KB")


def ambience():
    """A tanpura-like drone on D under a slow pad. Partials land on whole cycles, so the loop has no seam."""
    s = 24; k = t(s); x = np.zeros((len(k), 2)); q = lambda f: round(f * s) / s
    for f, a in [(36.7, .5), (73.4, .55), (110, .3), (146.8, .22), (220, .07), (293.7, .045)]:
        for det, pan in [(-.12, .25), (.12, .75)]:
            lfo = .7 + .3 * np.sin(2 * np.pi * k * round(1 + 3 * rng.random()) / s + rng.random() * 6)
            v = a * lfo * np.sin(2 * np.pi * q(f + det) * k + rng.random() * 6)
            x[:, 0] += v * (1 - pan); x[:, 1] += v * pan
    plucks = np.zeros(len(k) + 8 * R)
    for i, f in enumerate([110, 146.8, 146.8, 73.4] * 3):
        p = t(6); n = sum(np.sin(2 * np.pi * f * m * p) / m ** 1.25 * np.exp(-p * (.5 + .22 * m)) for m in range(1, 13)) * (1 - np.exp(-p * 60))
        at(plucks, n, i * 2, .1)
    plucks[: 8 * R] += plucks[len(k):]
    air = band(noise(s), 180, 900); f = 2 * R; ramp = np.linspace(0, 1, f); air[:f] = air[:f] * ramp + air[-f:] * (1 - ramp)
    x += plucks[: len(k), None] + .02 * air[:, None]
    save("ambience", x, .5, "72k", loop=True)


def wake():
    """The lamp trembles: metal rattle over a rising sub."""
    s = 3.4; n = int(s * R); k = t(s); x = np.zeros(n)
    x += sweep(n, 34, 72) * env(n, (0, 0), (2.6, .95), (3.4, 0)) * .9
    for i, w in enumerate(np.cumsum(np.geomspace(.16, .035, 42))):
        if w < s - .2: at(x, bell(1700 + 900 * rng.random(), .16, .8) * np.exp(-t(.16) * 26), w, .05 + .16 * i / 42)
    x += band(noise(s), 90, 420) * env(n, (0, 0), (2.7, .8), (3.4, 0)) * .5
    save("wake", hall(x, 1.8, .3), .75)


def ignite():
    s = 2.6; n = int(s * R); x = filtered_sweep(s, 300, 3800, .8, .5) * env(n, (0, 0), (.1, 1), (.5, .6), (2.4, 0)) * .8
    x += sweep(n, 120, 38, .4) * env(n, (0, 0), (.03, 1), (1.3, 0))
    for i in range(16): at(x, bell(1400 * 2 ** (rng.integers(0, 14) / 7), .9), .15 + i * .09, .05)
    save("ignite", hall(x, 2.4, .35), .85)


def emerge():
    """The Genie rises: a long low swell, wind circling upward, then a soft boom."""
    s = 5.2; n = int(s * R); k = t(s); x = filtered_sweep(s, 140, 2100, .55, 1.5) * env(n, (0, 0), (3.5, .95), (5.1, 0)) * .75
    x *= 1 + .35 * np.sin(2 * np.pi * (1.2 + k * 1.1) * k)
    for f in (55, 73.4, 110, 146.8): x += np.sin(2 * np.pi * f * k + 2 * np.sin(2 * np.pi * .7 * k)) * env(n, (0, 0), (3.6, .55), (5.1, 0)) * .28
    b = t(1.5); at(x, np.sin(2 * np.pi * np.cumsum(30 + 60 * np.exp(-b * 9)) / R) * np.exp(-b * 3), 3.55, 1)
    save("emerge", hall(x, 2.8, .35), .85)


def title():
    s = 4.2; n = int(s * R); x = np.zeros(n)
    for i in range(46): at(x, bell(587.3 * 2 ** (rng.choice([0, 2, 4, 7, 9, 12, 14, 16, 19]) / 12) * rng.choice([1, 2]), 1.2), 2.1 * (i / 46) ** .75, .03 + .05 * i / 46)
    for f in (73.4, 146.8, 220, 293.7, 440, 587.3, 740): at(x, bell(f, 2.1, .5), 2.05, .34)
    b = t(1.6); at(x, np.sin(2 * np.pi * np.cumsum(36 + 50 * np.exp(-b * 10)) / R) * np.exp(-b * 2.6), 2.05, .9)
    x += filtered_sweep(s, 900, 7000, .5) * env(n, (0, 0), (2, .55), (2.4, 0)) * .3
    save("title", hall(x, 3.2, .42), .8)


def portal():
    s = 4.6; n = int(s * R); k = t(s); x = filtered_sweep(s, 90, 5200, .7, 1.7) * env(n, (0, 0), (3.1, 1), (3.4, .5), (4.5, 0))
    x += sweep(n, 40, 190, 2) * env(n, (0, 0), (3.1, .8), (3.5, 0)) * .7
    x *= 1 + .4 * np.sin(2 * np.pi * (2 + 2 * k) * k)
    b = t(1.4); at(x, np.sin(2 * np.pi * np.cumsum(30 + 80 * np.exp(-b * 9)) / R) * np.exp(-b * 3), 3.1, 1.1)
    save("portal", hall(x, 2.6, .35), .85)


def tick():
    x = bell(1174.7, .35, .7) * np.exp(-t(.35) * 12) + .25 * band(noise(.35), 2500, 7000) * np.exp(-t(.35) * 90)
    save("tick", np.stack([x, x], 1), .4, "64k")


out.mkdir(parents=True, exist_ok=True)
for make in (ambience, wake, ignite, emerge, title, portal, tick): make()
