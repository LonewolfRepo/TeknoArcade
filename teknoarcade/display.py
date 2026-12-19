"""Display and Sound: set once in Settings, handed to each emulator when a game starts.

settings.yaml:
    display: {shape: keep, pixels: sharp, scanlines: false, fps: false}
    sound: {volume: 100}
A game's own settings (game_settings.py, the profile's settings/wal) are laid on top, so a game
can still differ."""
from __future__ import annotations

import math

DISPLAY = {"shape": "keep", "pixels": "sharp", "scanlines": False, "fps": False}
SOUND = {"volume": 100}


def resolve(settings: dict) -> dict:
    return {**DISPLAY, **(settings.get("display") or {}), **SOUND, **(settings.get("sound") or {})}


def _db(volume: int) -> float:
    """Percent of full volume as decibels of attenuation (100 -> 0, 50 -> -6, 0 -> the floor)."""
    return max(-32.0, 20 * math.log10(volume / 100)) if volume > 0 else -32.0


def retroarch(d: dict, crt: dict) -> dict:
    """retroarch.cfg lines. `crt`: the shader lines for scanlines (empty when none is installed)."""
    out = {"video_smooth": "true" if d["pixels"] == "smooth" else "false",
           "video_scale_integer": "true" if d["shape"] == "integer" else "false",
           "fps_show": "true" if d["fps"] else "false",
           "audio_volume": f"{_db(d['volume']):.1f}"}
    # shortcut: "stretch" keeps the shape in RetroArch: its aspect_ratio_index numbers differ between
    # versions (1.8 on the test PC); map "Full" once checked on a cabinet's RetroArch
    out["video_aspect_ratio_auto"] = "true"
    if d["scanlines"]:
        out.update(crt)
    return out


def mame_args(d: dict) -> list[str]:
    args = ["-keepaspect" if d["shape"] != "stretch" else "-nokeepaspect",
            "-filter" if d["pixels"] == "smooth" else "-nofilter",
            "-volume", str(round(_db(d["volume"])))]
    if d["scanlines"]:
        args += ["-video", "bgfx", "-bgfx_screen_chains", "crt-geom"]
    return args


def supermodel(d: dict) -> dict:
    return {"SoundVolume": str(d["volume"]), "MusicVolume": str(d["volume"])}


def wal_env(d: dict) -> dict:
    """windowsarcadeloader's environment: picture shape and volume (scanlines: not offered by it)."""
    return {"WAL_KEEP_ASPECT_RATIO": "0" if d["shape"] == "stretch" else "1", "WAL_VOLUME": str(d["volume"])}
