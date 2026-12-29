"""Memory addons: bytes changed in a PC arcade game while it runs. Windows only.

    memory:
      - {at: 0x1a2b0, was: "0A", to: "14"}
      - {module: game.dll, at: 0x400, was: "74 05", to: "90 90"}

`at` counts from the start of the game's exe in memory, or of the module: a file in the game's folder. Nothing is
written before every line of the list finds its `was` bytes, and only in the game TeknoArcade started. The game is
looked at from its start for WAIT seconds, as one that unpacks itself has its real bytes only after a while."""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path
from typing import Callable

WAIT = 60
MAX_LINES, MAX_BYTES = 200, 256
_BYTES = re.compile(r"[0-9a-fA-F]{2}( ?[0-9a-fA-F]{2})*")
_MODULE = re.compile(r"[\w .+()-]+")  # a file name, never a path


def problem(lines) -> str:
    """Why a `memory` list can't be used, "" when it can."""
    if not isinstance(lines, list) or len(lines) > MAX_LINES:
        return f"Its memory must be a list of {MAX_LINES} lines at most."
    for n, line in enumerate(lines, 1):
        if not isinstance(line, dict) or not {"at", "was", "to"} <= line.keys() <= {"module", "at", "was", "to"}:
            return f"Line {n} of its memory needs at, was and to."
        if type(line["at"]) is not int or not 0 <= line["at"] < 1 << 32:
            return f"Line {n} of its memory: at must be a number, such as 0x1a2b0."
        if not all(isinstance(line[k], str) and _BYTES.fullmatch(line[k]) for k in ("was", "to")):
            return f'Line {n} of its memory: was and to must be bytes in quotes, such as "74 05".'
        if not len(bytes.fromhex(line["was"])) == len(bytes.fromhex(line["to"])) <= MAX_BYTES:
            return f"Line {n} of its memory: was and to must be equally long, {MAX_BYTES} bytes at most."
        if not isinstance(line.get("module", "x"), str) or not _MODULE.fullmatch(line.get("module", "x")):
            return f"Line {n} of its memory: module must be the name of a file, such as game.dll."
    return "It changes the same bytes twice." if any(overlap([a], lines[:i]) for i, a in enumerate(lines)) else ""


def overlap(a: list[dict], b: list[dict]) -> bool:
    return any((x.get("module") or "").lower() == (y.get("module") or "").lower()
               and x["at"] < y["at"] + len(bytes.fromhex(y["was"])) and y["at"] < x["at"] + len(bytes.fromhex(x["was"]))
               for x in a for y in b)


def put(lines: list[dict], base: Callable, read: Callable, write: Callable) -> bool:
    """Write every line, or none: False when one doesn't find its bytes (yet).
    base(module or None) -> its address and size, or None; read(address, n) -> bytes or None; write(address, bytes) -> bool."""
    todo = []
    for line in lines:
        was, to, where = bytes.fromhex(line["was"]), bytes.fromhex(line["to"]), base(line.get("module"))
        if not where or line["at"] + len(was) > where[1] or read(where[0] + line["at"], len(was)) != was:
            return False
        todo.append((where[0] + line["at"], was, to))
    for n, (at, _, to) in enumerate(todo):
        if not write(at, to):
            for back, was, _ in todo[:n + 1]:
                write(back, was)
            raise OSError("Windows didn't let TeknoArcade change the game's memory")
    return True


def watch(game: subprocess.Popen, folder: Path, addons: list[tuple[str, list[dict]]]) -> list[str]:
    """Apply each addon's lines as soon as they fit; what happened to each, for the log."""
    from .verify import loader_exe
    exe = Path(loader_exe(next(folder.glob("*.windowsloader"))).replace("\\", "/")).name
    waiting, notes, start = list(addons), [], time.monotonic()
    while waiting and game.poll() is None and (spent := time.monotonic() - start) < WAIT:
        for pid in _family(game.pid):
            modules = _modules(pid, folder)
            if exe.lower() not in modules:
                continue  # the loader, or the game before Windows has loaded it
            try:
                with _Process(pid) as p:
                    for item in list(waiting):
                        if put(item[1], lambda m: modules.get((m or exe).lower()), p.read, p.write):
                            waiting.remove(item)
                            notes.append(f"addon {item[0]}: memory changed after {time.monotonic() - start:.1f} seconds")
            except OSError as e:
                return notes + [f"warning: addon {name}: {e}" for name, _ in waiting]
        time.sleep(0.01 if spent < 10 else 0.2)
    return notes + [f"warning: addon {name}: the game doesn't have the bytes it looks for, so its memory is unchanged" for name, _ in waiting]


# --- Windows -------------------------------------------------------------------------------------------
if os.name == "nt":
    import ctypes
    from ctypes import wintypes as w

    _k = ctypes.WinDLL("kernel32", use_last_error=True)
    _PTR, _SIZE = ctypes.c_void_p, ctypes.c_size_t

    class _ProcessEntry(ctypes.Structure):
        _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("pid", w.DWORD), ("heap", _SIZE), ("module", w.DWORD),
                    ("threads", w.DWORD), ("parent", w.DWORD), ("priority", w.LONG), ("flags", w.DWORD), ("exe", w.WCHAR * 260)]

    class _ModuleEntry(ctypes.Structure):
        _fields_ = [("dwSize", w.DWORD), ("module", w.DWORD), ("pid", w.DWORD), ("usage", w.DWORD), ("usage2", w.DWORD),
                    ("base", _PTR), ("size", w.DWORD), ("handle", w.HMODULE), ("name", w.WCHAR * 256), ("path", w.WCHAR * 260)]

    for _name, _result, _args in (
            ("CreateToolhelp32Snapshot", w.HANDLE, [w.DWORD, w.DWORD]), ("CloseHandle", w.BOOL, [w.HANDLE]),
            ("Process32FirstW", w.BOOL, [w.HANDLE, _PTR]), ("Process32NextW", w.BOOL, [w.HANDLE, _PTR]),
            ("Module32FirstW", w.BOOL, [w.HANDLE, _PTR]), ("Module32NextW", w.BOOL, [w.HANDLE, _PTR]),
            ("OpenProcess", w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]),
            ("ReadProcessMemory", w.BOOL, [w.HANDLE, _PTR, _PTR, _SIZE, _PTR]),
            ("WriteProcessMemory", w.BOOL, [w.HANDLE, _PTR, _PTR, _SIZE, _PTR]),
            ("VirtualProtectEx", w.BOOL, [w.HANDLE, _PTR, _SIZE, w.DWORD, _PTR]),
            ("FlushInstructionCache", w.BOOL, [w.HANDLE, _PTR, _SIZE])):
        getattr(_k, _name).restype, getattr(_k, _name).argtypes = _result, _args


def _list(kind: int, pid: int, entry, first: str, following: str) -> list:
    snap = _k.CreateToolhelp32Snapshot(kind, pid)
    if snap in (None, _PTR(-1).value):
        return []  # the process ended, or is just starting
    out = []
    try:
        e = entry()
        e.dwSize = ctypes.sizeof(entry)
        more = getattr(_k, first)(snap, ctypes.byref(e))
        while more:
            out.append(entry.from_buffer_copy(e))
            more = getattr(_k, following)(snap, ctypes.byref(e))
    finally:
        _k.CloseHandle(snap)
    return out


def _family(pid: int) -> list[int]:
    """The process and every process it started, and those they started."""
    children: dict[int, list[int]] = {}
    for e in _list(0x2, 0, _ProcessEntry, "Process32FirstW", "Process32NextW"):
        children.setdefault(e.parent, []).append(e.pid)
    out = [pid]
    for p in out:
        out += [c for c in children.get(p, []) if c not in out]
    return out


def _modules(pid: int, folder: Path) -> dict[str, tuple[int, int]]:
    """{file name in small letters: (address, size)} of the game's own modules, never Windows' or the loader's."""
    roots = tuple(os.path.normcase(p).rstrip("\\") + "\\" for p in (str(folder), os.path.realpath(folder)))
    out = {}
    for e in _list(0x8 | 0x10, pid, _ModuleEntry, "Module32FirstW", "Module32NextW"):  # 0x10: 32-bit ones too
        if os.path.normcase(e.path).startswith(roots):
            out.setdefault(e.name.lower(), (e.base, e.size))
    return out


class _Process:
    def __init__(self, pid: int):
        self.handle = _k.OpenProcess(0x8 | 0x10 | 0x20, False, pid)  # change, read and write its memory
        if not self.handle:
            raise OSError("Windows didn't let TeknoArcade open the game's memory")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        _k.CloseHandle(self.handle)

    def read(self, at: int, n: int) -> bytes | None:
        buf, got = ctypes.create_string_buffer(n), _SIZE()
        ok = _k.ReadProcessMemory(self.handle, at, buf, n, ctypes.byref(got))
        return buf.raw if ok and got.value == n else None

    def write(self, at: int, data: bytes) -> bool:
        old, got = w.DWORD(), _SIZE()
        if not _k.VirtualProtectEx(self.handle, at, len(data), 0x40, ctypes.byref(old)):  # code can't be written as it is
            return False
        ok = _k.WriteProcessMemory(self.handle, at, data, len(data), ctypes.byref(got))
        _k.VirtualProtectEx(self.handle, at, len(data), old.value, ctypes.byref(old))
        _k.FlushInstructionCache(self.handle, at, len(data))
        return bool(ok) and got.value == len(data)
