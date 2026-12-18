"""Wheels, pedals and shifters, set up in the menu's Settings (no other program).

settings.yaml `wheels:` holds each device's calibration by its SDL name, in windowsarcadeloader's
own format (its crates/launcher/src/wheels.rs: steering {axis, left, center, right}, gas / brake /
clutch {axis, rest, full}, buttons {gamepad button: raw source}). At a game's start it goes to the
loader's userprofiles/wheels.yaml, which reads a calibrated wheel as a gamepad in every game."""
from __future__ import annotations

from pathlib import Path

import yaml

# the calibration steps: (id, prompt); "rest" is read when the setup starts
STEPS = [("left", "Turn the wheel fully LEFT and hold it"), ("right", "Turn the wheel fully RIGHT and hold it"),
         ("gas", "Press the GAS pedal all the way down"), ("brake", "Press the BRAKE pedal all the way down"),
         ("clutch", "Press the CLUTCH all the way down (no clutch? wait, it skips)")]
# the wheel's buttons, as the gamepad buttons the loader gives them (its wheels.rs BUTTONS)
BUTTONS = [("a", "the button for A (B4, OK)"), ("b", "the button for B (B5)"), ("x", "the button for X (B1)"),
           ("y", "the button for Y (B2)"), ("start", "START"), ("back", "COIN (View / Back)"),
           ("l3", "SERVICE"), ("r3", "TEST"), ("dpup", "D-pad UP"), ("dpdown", "D-pad DOWN"),
           ("dpleft", "D-pad LEFT"), ("dpright", "D-pad RIGHT")]
SHIFT = [("r1", "SHIFT UP (right paddle, or push the sequential shifter up)"),
         ("l1", "SHIFT DOWN (left paddle, or pull the shifter down)")]
_HAT = {"1": "up", "2": "right", "4": "down", "8": "left"}


def source(raw: str) -> str:
    """The menu's capture (b3, h0.1, +a2) as a loader raw source (button3, hat0up, +axis2)."""
    if raw.startswith("b"):
        return f"button{raw[1:]}"
    if raw.startswith("h"):
        hat, _, bit = raw[1:].partition(".")
        return f"hat{hat}{_HAT.get(bit, 'up')}"
    return f"{raw[0]}axis{raw[2:]}"


def calibration(steps: dict) -> tuple[str, dict]:
    """(device name, calibration) from a finished setup: {step: {name, axis, rest, value}}."""
    name = next((s["name"] for s in steps.values() if s.get("name")), "")
    cal: dict = {}
    if "left" in steps and "right" in steps and steps["left"]["axis"] == steps["right"]["axis"]:
        cal["steering"] = {"axis": steps["left"]["axis"], "left": steps["left"]["value"],
                           "center": steps["left"]["rest"], "right": steps["right"]["value"]}
    for pedal in ("gas", "brake", "clutch"):
        if pedal in steps:
            cal[pedal] = {"axis": steps[pedal]["axis"], "rest": steps[pedal]["rest"], "full": steps[pedal]["value"]}
    return name, cal


def summary(cal: dict | None) -> str:
    if not cal:
        return "Not set up"
    parts = [p for p in ("steering", "gas", "brake", "clutch") if p in cal]
    return ", ".join(parts).capitalize() + (f"; {len(cal.get('buttons', {}))} buttons" if cal.get("buttons") else "")


def file(wal_root: Path, wheels: dict | None) -> tuple[Path, str] | None:
    """The loader's userprofiles/wheels.yaml with ours over what it already has (a wheel calibrated
    elsewhere stays); None when there is nothing to change."""
    if not wheels:
        return None
    path = wal_root / "userprofiles" / "wheels.yaml"
    have = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
    merged = {**have, **wheels}
    if merged == have:
        return None
    return path, ("# Wheel calibrations, by device name: read as gamepads (written by TeknoArcade's Settings)\n"
                  + yaml.safe_dump(merged, sort_keys=False))
