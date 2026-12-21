"""G5: the game's sounds, cut from the files as downloaded (assets/sounds/source,
or assets/sounds itself, where new ones are put first) and made one loudness,
and the school bell made here.

    .venv/bin/python tools/make_sounds.py [--only NAME ...]

Each of CUTS: a stretch of a source file (seconds; None: to its end), the
silence at either end trimmed, mono 44.1 kHz 16-bit WAV in assets/sounds/game,
its loudness (RMS of where it sounds) at LOUDNESS times its own ``gain``,
never past PEAK. How loud each plays in the game is frontend3d.sound3d's.
"""

from __future__ import annotations

import argparse
import array
import math
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = (ROOT / "assets" / "sounds" / "source", ROOT / "assets" / "sounds")
OUT = ROOT / "assets" / "sounds" / "game"
RATE = 44100
LOUDNESS = 0.16  # RMS, of 1.0 full scale
PEAK = 0.95
SILENT = 0.02  # trimmed off either end below this
FADE_S = 0.01

DOOR = "846922__onursamli__wooden-door-1-open-close-lock.wav"
FLUSH = "沖水聲.wav"
GROWL = "539219__alejandrodiaz17__stomach-growls-after-drinking.m4a"
# name: (source, start s, end s or None, gain, fade out s)
CUTS: dict[str, tuple[str, float, float | None, float, float]] = {
    "creak1": ("creak1.ogg", 0.0, None, 0.8, FADE_S),
    "creak2": ("creak2.ogg", 0.0, None, 0.8, FADE_S),
    "creak3": ("creak3.ogg", 0.0, None, 0.8, FADE_S),
    "lock": (DOOR, 1.55, 2.15, 1.0, 0.05),  # the user: 1.70 s
    "unlock": (DOOR, 3.25, 4.0, 1.0, 0.05),  # the user: 3.40 s
    "knock": ("193873__ligidium__door-knock-42.wav", 0.0, 0.7, 1.0, FADE_S),
    "flush1": (FLUSH, 0.0, 7.0, 1.0, 0.8),
    "flush2": (FLUSH, 37.1, 44.5, 1.0, 0.8),
    "flush3": (FLUSH, 71.4, 83.5, 1.0, 1.2),
    "hover": ("選單游標移到選項上（輕點聲).mp3", 0.0, None, 0.6, FADE_S),
    "confirm": ("選單確定（較重的點擊聲）.mp3", 0.0, None, 0.8, FADE_S),
    "pass": ("kids-saying-yay-sound-effect_3.mp3", 0.0, 4.0, 1.0, 0.4),  # G5-3 (the user): the first 4 s (scenes.CHEER_S)
    "fail_female": ("aww-im-a-failure.mp3", 0.0, None, 1.0, 0.1),
    "fail_male": ("failure_QNQBqjY.mp3", 0.0, None, 1.0, 0.1),
    "failing": ("chicken-on-tree-screaming.mp3", 0.0, 2.9, 1.0, 0.6),  # scenes.FAILING_S 2.5
    # G4-7: the belly rumbling before a cramp (chosen by where it sounds
    # lowest and fullest; the user to listen)
    "growl1": (GROWL, 28.6, 30.2, 1.0, 0.2),
    "growl2": (GROWL, 151.0, 152.9, 1.0, 0.2),
    "growl3": (GROWL, 176.9, 178.6, 1.0, 0.2),
    # G5-3 (the user): seen in the other gender's restroom (2 s to get away,
    # then the head shaken: caught.SPOTTED_AFTER_S, CAUGHT_AFTER_S)
    "spotted": ("wait-a-minute-who-are-you_TKLepzC.mp3", 0.0, None, 1.0, 0.2),
    "poop": ("among-us-role-reveal-sound.mp3", 0.0, None, 1.0, 0.3),  # a clogged toilet found
    "barged": ("movie_1.mp3", 0.0, None, 1.0, 0.1),  # a door pushed open on someone
    "cut_in": ("shocked-sound-effect.mp3", 0.0, None, 1.0, 0.1),  # one cuts in ahead of the player
    "joined": ("discord-notification.mp3", 0.0, None, 0.8, FADE_S),  # a place in a line
    "lost": ("undertakers-bell_2UwFCIe.mp3", 0.0, None, 1.0, 0.3),  # the place lost
    "push": ("dry-fart.mp3", 0.0, None, 1.0, 0.03),  # each push
    "class": ("elevator_2jN6tnc.mp3", 0.0, None, 0.8, 1.0),  # the class (scenes.CLASS_TIME_S)
    "npc_fart": ("fart-meme-sound.mp3", 0.0, None, 0.9, 0.1),  # an NPC sits down
    "running": ("huss-huss-huss_LEJDb5h.mp3", 0.0, None, 0.8, 0.05),  # the player running (looped)
}
# The bell (the Westminster quarters, as Taiwan's schools ring them): two
# phrases of four, each note a struck bell (a few partials, dying away).
BELL_NOTES = ("E5", "G#5", "F#5", "B4", "E5", "F#5", "G#5", "E5")
BELL_NOTE_S = 0.55
BELL_RING_S = 2.2  # the last note's ring, after the tune
SEMITONES = {"C": -9, "C#": -8, "D": -7, "D#": -6, "E": -5, "F": -4, "F#": -3, "G": -2, "G#": -1, "A": 0, "A#": 1, "B": 2}


def find(name: str) -> Path:
    for folder in SOURCES:
        if (folder / name).exists():
            return folder / name
    raise FileNotFoundError(f"{name}: not in {', '.join(str(folder) for folder in SOURCES)}")


def decode(path: Path, start: float, end: float | None) -> list[float]:
    """Mono samples (-1..1) at RATE, from ``start`` to ``end`` seconds."""
    from panda3d.core import Datagram, Filename, MovieAudio, loadPrcFileData

    loadPrcFileData("make-sounds", "notify-level fatal")
    cursor = MovieAudio.get(Filename.fromOsSpecific(str(path))).open()
    rate, channels = cursor.audioRate(), cursor.audioChannels()
    end = cursor.length() if end is None else min(end, cursor.length())
    if start > 0:
        cursor.seek(start)
    data = Datagram()
    cursor.readSamples(max(0, int((end - start) * rate)), data)
    raw = array.array("h")
    raw.frombytes(bytes(data.getMessage()))
    mono = [sum(raw[i:i + channels]) / channels / 32768 for i in range(0, len(raw) - channels + 1, channels)]
    if rate == RATE:
        return mono
    step, out, at = rate / RATE, [], 0.0
    while at < len(mono) - 1:  # linear, enough for these
        whole = int(at)
        out.append(mono[whole] + (mono[whole + 1] - mono[whole]) * (at - whole))
        at += step
    return out


def trim(samples: list[float]) -> list[float]:
    loud = [i for i, sample in enumerate(samples) if abs(sample) > SILENT]
    if not loud:
        return samples
    pad = int(0.005 * RATE)
    return samples[max(0, loud[0] - pad):loud[-1] + pad]


def level(samples: list[float], gain: float, fade_out_s: float) -> list[float]:
    """At LOUDNESS * gain (never past PEAK), faded in and out."""
    sounding = [sample for sample in samples if abs(sample) > SILENT] or samples
    rms = math.sqrt(sum(sample * sample for sample in sounding) / len(sounding)) or 1.0
    peak = max(abs(sample) for sample in samples) or 1.0
    scale = min(LOUDNESS * gain / rms, PEAK / peak)
    out = [sample * scale for sample in samples]
    fade_in, fade_out = int(FADE_S * RATE), int(fade_out_s * RATE)
    for i in range(min(fade_in, len(out))):
        out[i] *= i / fade_in
    for i in range(min(fade_out, len(out))):
        out[-1 - i] *= i / fade_out
    return out


def bell() -> list[float]:
    """The school bell (BELL_NOTES), made here."""
    total = int((len(BELL_NOTES) * BELL_NOTE_S + BELL_RING_S) * RATE)
    out = [0.0] * total
    for index, note in enumerate(BELL_NOTES):
        name, octave = note[:-1], int(note[-1])
        pitch = 440.0 * 2 ** ((SEMITONES[name] + 12 * (octave - 4)) / 12)
        start = int(index * BELL_NOTE_S * RATE)
        # A struck bell: its partials (a hum under it, the strike above), each dying.
        partials = ((0.5, 0.35, 2.4), (1.0, 1.0, 1.6), (2.0, 0.45, 0.9), (2.76, 0.25, 0.5), (4.07, 0.12, 0.3))
        for i in range(total - start):
            t = i / RATE
            strike = min(1.0, t / 0.004)
            value = sum(amp * math.exp(-t / decay) * math.sin(2 * math.pi * pitch * ratio * t)
                        for ratio, amp, decay in partials)
            out[start + i] += 0.25 * strike * value
    return out


def write(name: str, samples: list[float]) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.wav"
    data = array.array("h", (max(-32767, min(32767, int(sample * 32767))) for sample in samples))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(data.tobytes())
    return path


def make(name: str) -> Path:
    if name == "bell":
        return write(name, level(bell(), 1.0, 0.3))
    source, start, end, gain, fade_out = CUTS[name]
    return write(name, level(trim(decode(find(source), start, end)), gain, fade_out))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="*", help="only these (CUTS' names, or bell)")
    names = parser.parse_args(argv).only or [*CUTS, "bell"]
    for name in names:
        path = make(name)
        with wave.open(str(path)) as made:
            print(f"{path.name}: {made.getnframes() / RATE:.2f} s")


if __name__ == "__main__":
    main()
