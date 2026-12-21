"""Inno Setup [Dirs] lines: one Games\\<system> folder per system (PC Games come from the stores instead)."""
from teknoarcade.launcher import load_data

for sid, system in load_data("systems.yaml").items():
    if system.get("emulator") != "pc":
        print(f'Name: "{{app}}\\Games\\{sid}"; Flags: uninsneveruninstall')
