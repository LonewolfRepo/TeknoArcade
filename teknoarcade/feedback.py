"""Force feedback, cabinet outputs (lamps, recoil, drive board) and lightguns, for every
emulator that has them. settings.yaml (a game profile's `feedback` overrides):

    feedback:
      ffb: {enabled: true, gain: 100}          # wheels; pads get rumble
           # also: invert, and per effect (percent of gain, 0-200): constant, spring, damper, vibration
      outputs: {enabled: false, port: 8000}    # MAME's network protocol: `teknoarcade outputs`
      guns: {enabled: false, recoil: true, recoil_ms: 10}  # lightguns (and mice) as guns

Outputs go out on MAME's network protocol (TCP, one `name = value` line each), which the
outputs hub, MAMEHooker and BackForceFeeder read."""
from __future__ import annotations

EFFECTS = ("constant", "spring", "damper", "vibration")
DEFAULT = {"ffb": {"enabled": True, "gain": 100, "invert": False, **{e: 100 for e in EFFECTS}},
           "outputs": {"enabled": False, "port": 8000},
           "guns": {"enabled": False, "recoil": True, "recoil_ms": 10}}


def resolve(profile: dict, settings: dict) -> dict:
    out = {k: dict(v) for k, v in DEFAULT.items()}
    for layer in (settings.get("feedback") or {}, profile.get("feedback") or {}):
        for part, values in layer.items():
            out.setdefault(part, {}).update(values or {})
    return out


def wal(fb: dict) -> dict:
    """windowsarcadeloader profile layer."""
    ffb = fb["ffb"]
    return {"input": {"ffb": {"enabled": bool(ffb["enabled"]), "gain": int(ffb["gain"]), "invert": bool(ffb["invert"]),
                              **{f"gain_{e}": int(ffb[e]) for e in EFFECTS}},
                      "guns_enabled": bool(fb["guns"]["enabled"])},
            "env": {"WAL_OUTPUTS": "1" if fb["outputs"]["enabled"] else "0",
                    "WAL_OUTPUTS_PORT": str(fb["outputs"]["port"]),
                    "WAL_OUTPUTS_RECOIL_ON": str(int(fb["guns"]["recoil_ms"])) if fb["guns"]["recoil"] else "0"}}


def mame_args(fb: dict) -> list[str]:
    # MAME's own network output server listens on port 8000 (fixed)
    out = ["-output", "network"] if fb["outputs"]["enabled"] else []
    # Settings > Light guns: guns (Windows sees Sinden and GunCon as mice) and mice aim, one per player; reload off screen
    guns = ["-lightgun", "-lightgun_device", "mouse", "-multimouse", "-offscreen_reload"] if fb["guns"]["enabled"] else []
    return out + guns


def supermodel_args(fb: dict) -> list[str]:
    args = ["-force-feedback"] if fb["ffb"]["enabled"] else []
    # Supermodel sends outputs as Windows messages (MAMEHooker's win32 protocol)
    return args + (["-outputs=win"] if fb["outputs"]["enabled"] else [])
