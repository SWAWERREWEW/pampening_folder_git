"""Оригинальные мелодии в духе шкатулки. Это не OST Genshin Impact."""

from __future__ import annotations

import array
import math
import random
import wave
from pathlib import Path

SR = 22050
TAU = 2.0 * math.pi


def _clip_norm(samples: list[float], peak: float = 0.89) -> array.array:
    mag = max((abs(s) for s in samples), default=1.0) or 1.0
    scale = peak * 32767.0 / mag
    return array.array(
        "h",
        (int(max(-32767, min(32767, s * scale))) for s in samples),
    )


def write_wav(path: Path, samples: list[float], sr: int = SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = _clip_norm(samples)
    with wave.open(str(path), "w") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sr)
        wav.writeframes(buf.tobytes())


def mix_at(buf: list[float], start: int, chunk: list[float], gain: float = 1.0) -> None:
    need = start + len(chunk)
    if need > len(buf):
        buf.extend([0.0] * (need - len(buf)))
    for i, sample in enumerate(chunk):
        buf[start + i] += sample * gain


def env_adsr(n: int, attack: float, decay: float, sustain: float, release: float) -> list[float]:
    a = max(1, int(attack * n))
    d = max(1, int(decay * n))
    r = max(1, int(release * n))
    s = max(0, n - a - d - r)
    out: list[float] = []
    for i in range(a):
        out.append(i / a)
    for i in range(d):
        out.append(1.0 - (1.0 - sustain) * (i / d))
    out.extend([sustain] * s)
    for i in range(n - len(out)):
        out.append(sustain * (1.0 - (i + 1) / r))
    if len(out) < n:
        out.extend([0.0] * (n - len(out)))
    return out[:n]


def bell_tone(freq: float, dur: float, brightness: float = 1.0) -> list[float]:
    n = int(dur * SR)
    out = [0.0] * n
    partials = (
        (1.0, 1.0, 1.8),
        (2.003, 0.42 * brightness, 1.15),
        (3.01, 0.16 * brightness, 0.75),
        (4.02, 0.07 * brightness, 0.5),
        (5.15, 0.03 * brightness, 0.35),
    )
    for i in range(n):
        t = i / SR
        acc = 0.0
        for ratio, amp, decay in partials:
            acc += amp * math.exp(-t / decay) * math.sin(TAU * freq * ratio * t)
        out[i] = acc
    return out


def pad_tone(freq: float, dur: float) -> list[float]:
    n = int(dur * SR)
    env = env_adsr(n, 0.18, 0.22, 0.55, 0.35)
    out = [0.0] * n
    for i in range(n):
        t = i / SR
        det = 1.0 + 0.003 * math.sin(TAU * 0.15 * t)
        s = (
            0.55 * math.sin(TAU * freq * det * t)
            + 0.22 * math.sin(TAU * freq * 2.0 * t)
            + 0.12 * math.sin(TAU * freq * 0.5 * t)
        )
        out[i] = s * env[i]
    return out


def breath(dur: float) -> list[float]:
    n = int(dur * SR)
    rng = random.Random(17)
    env = env_adsr(n, 0.22, 0.18, 0.7, 0.45)
    y = 0.0
    out = [0.0] * n
    for i in range(n):
        x = rng.uniform(-1.0, 1.0)
        y += 0.08 * (x - y)
        t = i / SR
        band = math.sin(TAU * 520.0 * t) * 0.15
        out[i] = (y * 0.85 + band * abs(y)) * env[i]
    return out


def voice_ooo(freq: float, dur: float) -> list[float]:
    n = int(dur * SR)
    env = env_adsr(n, 0.12, 0.1, 0.8, 0.28)
    out = [0.0] * n
    for i in range(n):
        t = i / SR
        f0 = freq * (1.0 + 0.011 * math.sin(TAU * 5.1 * t) + 0.004 * math.sin(TAU * 0.35 * t))
        s = (
            math.sin(TAU * f0 * t)
            + 0.38 * math.sin(TAU * 2.0 * f0 * t)
            + 0.14 * math.sin(TAU * 3.0 * f0 * t)
            + 0.05 * math.sin(TAU * 4.0 * f0 * t)
        )
        trem = 0.88 + 0.12 * math.sin(TAU * 3.4 * t)
        out[i] = s * env[i] * trem
    return out


def cheap_reverb(samples: list[float], delays: tuple[float, ...] = (0.028, 0.041, 0.063)) -> list[float]:
    out = samples[:]
    gains = (0.38, 0.29, 0.21)
    for delay_s, gain in zip(delays, gains):
        n = int(delay_s * SR)
        for i in range(n, len(out)):
            out[i] += gain * out[i - n]
    return out


def render_notes(events: list[tuple[float, float, float, float]], kind: str = "bell") -> list[float]:
    buf: list[float] = []
    for freq, start, dur, vel in events:
        if kind == "bell":
            chunk = bell_tone(freq, dur, brightness=0.9)
        elif kind == "pad":
            chunk = pad_tone(freq, dur)
        else:
            chunk = voice_ooo(freq, dur)
        mix_at(buf, int(start * SR), chunk, vel)
    return buf


def musicbox_night() -> list[float]:
    # A minor, original music-box phrase (not a game theme).
    a3, e4, a4, b4, c5, d5, e5, f5, g5, a5, c6 = (
        220.00, 329.63, 440.00, 493.88, 523.25, 587.33,
        659.25, 698.46, 783.99, 880.00, 1046.50,
    )
    step = 0.42
    melody = [
        a5, e5, c6, a5, b4, e5, d5, e5,
        f5, c6, a5, e5, d5, e5, a4, e4,
        a5, g5, f5, e5, d5, c5, b4, a4,
        c5, e5, a5, e5, c5, a4, e4, a3,
    ]
    events = []
    t = 0.35
    for i, freq in enumerate(melody):
        dur = 1.35 if (i + 1) % 8 == 0 else 0.95
        events.append((freq, t, dur, 0.72 if i % 2 == 0 else 0.55))
        t += step
    bass = [a3, a3, a4, e4, a3, a3, f5 / 4, e4]
    t = 0.35
    for i, freq in enumerate(bass * 4):
        events.append((freq, t, 1.6, 0.28))
        t += step * 4
    return cheap_reverb(render_notes(events, "bell"))


def winter_chimes() -> list[float]:
    e4, g4, b4, d5, e5, g5, b5 = (329.63, 392.00, 493.88, 587.33, 659.25, 783.99, 987.77)
    motif = [e5, b4, g5, e5, d5, b4, g4, e4, b5, g5, e5, b4]
    events = []
    t = 0.4
    rng = random.Random(3)
    for i, freq in enumerate(motif * 2):
        events.append((freq, t, rng.uniform(1.4, 2.4), rng.uniform(0.4, 0.75)))
        t += rng.uniform(0.55, 1.15)
        if i % 3 == 0:
            events.append((freq / 2, t - 0.2, 2.8, 0.22))
    return cheap_reverb(render_notes(events, "bell"))


def vocalise_damsel() -> list[float]:
    d4, f4, a4, g4, e4, c4, a3 = (293.66, 349.23, 440.00, 392.00, 329.63, 261.63, 220.00)
    phrase = [
        (d4, 1.1), (f4, 1.1), (a4, 1.8), (g4, 1.0),
        (f4, 1.0), (e4, 1.6), (d4, 2.2),
        (a4, 1.0), (c4 * 2, 1.2), (a4, 1.5), (g4, 1.1),
        (f4, 1.4), (e4, 1.8), (d4, 2.6),
    ]
    events = []
    t = 0.5
    for freq, dur in phrase:
        events.append((freq, t, dur + 0.25, 0.8))
        events.append((freq * 0.5, t, dur + 0.4, 0.22))
        t += dur
    voiced = render_notes(events, "voice")
    pad = render_notes([(a3, 0.4, t, 0.18), (d4, 8.0, 6.0, 0.12)], "pad")
    mix_at(voiced, 0, pad, 1.0)
    return cheap_reverb(voiced, delays=(0.034, 0.052, 0.08))


def fatui_lullaby() -> list[float]:
    f3, c4, f4, ab4, bb4, c5, eb5, f5 = (
        174.61, 261.63, 349.23, 415.30, 466.16, 523.25, 622.25, 698.46,
    )
    melody = [
        f5, c5, ab4, f4, eb5, c5, bb4, ab4,
        f5, eb5, c5, ab4, bb4, c5, f4, f3,
        ab4, c5, f5, c5, eb5, bb4, ab4, f4,
    ]
    events = []
    t = 0.3
    step = 0.48
    for i, freq in enumerate(melody):
        events.append((freq, t, 1.2, 0.7))
        if i % 4 == 0:
            events.append((f3 if i % 8 == 0 else c4, t, 2.1, 0.25))
        t += step
    bells = render_notes(events, "bell")
    drone = render_notes([(f3, 0.0, t + 1.5, 0.2), (c4, 4.5, 8.0, 0.12)], "pad")
    mix_at(bells, 0, drone, 1.0)
    return cheap_reverb(bells)


def quiet_sigh() -> list[float]:
    buf: list[float] = []
    mix_at(buf, 0, breath(3.2), 0.9)
    mix_at(buf, int(1.6 * SR), bell_tone(440.0, 3.4, 0.55), 0.35)
    mix_at(buf, int(2.35 * SR), bell_tone(659.25, 3.8, 0.4), 0.22)
    mix_at(buf, int(0.4 * SR), pad_tone(220.0, 4.8), 0.18)
    # fade out tail
    extra = int(1.2 * SR)
    buf.extend([0.0] * extra)
    n = len(buf)
    for i in range(n):
        fade = 1.0
        if i > n - extra:
            fade = max(0.0, (n - i) / extra)
        buf[i] *= fade
    return cheap_reverb(buf, delays=(0.02, 0.037))


def generate_all(root: Path) -> list[Path]:
    startup = root / "sounds" / "startup"
    library = root / "sounds" / "library"
    jobs = [
        (startup / "quiet_sigh.wav", quiet_sigh),
        (library / "musicbox_night.wav", musicbox_night),
        (library / "winter_chimes.wav", winter_chimes),
        (library / "vocalise_damsel.wav", vocalise_damsel),
        (library / "fatui_lullaby.wav", fatui_lullaby),
    ]
    written: list[Path] = []
    for path, fn in jobs:
        if path.exists() and path.stat().st_size > 1000:
            continue
        write_wav(path, fn())
        written.append(path)
    return written


if __name__ == "__main__":
    created = generate_all(Path(__file__).resolve().parent)
    if created:
        print("created:")
        for path in created:
            print(" ", path)
    else:
        print("default sounds already exist")
