"""Force feedback, cabinet outputs (lamps, recoil, drive board) and lightguns, for every
emulator that has them. settings.yaml (a game profile's `feedback` overrides):

    feedback:
      ffb: {enabled: true, gain: 100}          # wheels; pads get rumble
      outputs: {enabled: false, port: 8000}    # MAME's network protocol: `teknoarcade outputs`
      guns: {enabled: false, recoil: true}     # lightguns (and mice) as guns

Outputs go out on MAME's network protocol (TCP, one `name = value` line each), which the
outputs hub, MAMEHooker and BackForceFeeder read."""
from __future__ import annotations

DEFAULT = {"ffb": {"enabled": True, "gain": 100}, "outputs": {"enabled": False, "port": 8000},
           "guns": {"enabled": False, "recoil": True}}


def resolve(profile: dict, settings: dict) -> dict:
    out = {k: dict(v) for k, v in DEFAULT.items()}
    for layer in (settings.get("feedback") or {}, profile.get("feedback") or {}):
        for part, values in layer.items():
            out.setdefault(part, {}).update(values or {})
    return out


def wal(fb: dict) -> dict:
    """windowsarcadeloader profile layer."""
    return {"input": {"ffb": {"enabled": bool(fb["ffb"]["enabled"]), "gain": int(fb["ffb"]["gain"])},
                      "guns_enabled": bool(fb["guns"]["enabled"])},
            "env": {"WAL_OUTPUTS": "1" if fb["outputs"]["enabled"] else "0",
                    "WAL_OUTPUTS_PORT": str(fb["outputs"]["port"]),
                    **({} if fb["guns"]["recoil"] else {"WAL_OUTPUTS_RECOIL_ON": "0"})}}


def mame_args(fb: dict) -> list[str]:
    # MAME's own network output server listens on port 8000 (fixed)
    return ["-output", "network"] if fb["outputs"]["enabled"] else []


def supermodel_args(fb: dict) -> list[str]:
    args = ["-force-feedback"] if fb["ffb"]["enabled"] else []
    # Supermodel sends outputs as Windows messages (MAMEHooker's win32 protocol)
    return args + (["-outputs=win"] if fb["outputs"]["enabled"] else [])
