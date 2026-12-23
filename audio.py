"""Voiceover (Kokoro, runs offline) and a soft generated music bed."""
import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

RATE = 24000
GAP = 0.22


def speak(beats, voice, models="models"):
    tts = Kokoro(f"{models}/model.onnx", f"{models}/voices.bin")
    parts, times, t = [], [], 0.0
    for b in beats:
        wav, rate = tts.create(b.say, voice=voice, speed=1.08, lang="en-us")
        assert rate == RATE
        parts += [wav, np.zeros(int(GAP * RATE), np.float32)]
        times.append((t, t + len(wav) / RATE))
        t += len(wav) / RATE + GAP
    return np.concatenate(parts), times


def music(seconds, seed):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * RATE)) / RATE
    out = np.zeros_like(t)
    root = rng.choice([49.0, 55.0, 58.27, 65.41])
    bar = 60 / rng.choice([92, 100, 108]) * 4
    chords = [(0, 7, 12, 15), (-4, 3, 8, 12), (3, 10, 15, 19), (-2, 5, 10, 14)]
    for i in range(int(seconds / bar) + 1):
        local = t - i * bar
        on = (local >= 0) & (local < bar)
        x = local[on]
        env = np.minimum(1, x / 0.25) * np.minimum(1, (bar - x) / 0.25)
        for n in chords[i % 4]:
            out[on] += np.sin(2 * np.pi * root * 2 * 2 ** (n / 12) * x) * env * 0.12
        beat = x % (bar / 4)
        out[on] += np.sin(2 * np.pi * 48 * beat + 5 * np.exp(-beat * 30)) * np.exp(-beat * 11) * 0.5
    return out


def make_audio(beats, path, seed, voice, tail=1.2):
    voice_wav, times = speak(beats, voice)
    voice_wav = np.concatenate([voice_wav, np.zeros(int(tail * RATE), np.float32)])
    voice_wav = voice_wav / max(np.abs(voice_wav).max(), 1e-6) * 0.85
    seconds = len(voice_wav) / RATE
    bed = music(seconds, seed)[:len(voice_wav)]
    fade = np.minimum(1, (seconds - np.arange(len(bed)) / RATE) / 1.0)
    sf.write(path, np.clip(voice_wav + bed * fade * 0.10, -1, 1), RATE)
    return seconds, times
