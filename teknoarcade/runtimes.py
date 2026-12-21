"""Runtimes that only an installer sets up (Visual C++ 2005/2008/2015-2022, PhysX, .NET 3.5): found from a game's
windowsarcadeloader profile, downloaded from the maker's own site and run only when Windows says the maker signed it.
The other runtimes the loader puts in its own folder by itself."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .launcher import curl_env, data_home, ps_quote

MS = "Microsoft Corporation"
# shortcut: x86 + x64 files only where games use both; Windows 10/11 x64 assumed
RUNTIMES = {
    "vcrun2005": {"name": "the Visual C++ 2005 redistributable", "maker": MS, "size": "3 MB",
                  "installed": "Microsoft Visual C++ 2005 Redistributable",
                  "files": [("https://download.microsoft.com/download/8/B/4/8B42259F-5D70-43F4-AC2E-4B208FD8D66A/vcredist_x86.EXE", "/q")]},
    "vcrun2008": {"name": "the Visual C++ 2008 redistributable", "maker": MS, "size": "4 MB",
                  "installed": "Microsoft Visual C++ 2008 Redistributable",
                  "files": [("https://download.microsoft.com/download/5/D/8/5D8C65CB-C849-4025-8E95-C3966CAFD8AE/vcredist_x86.exe", "/q"),
                            ("https://download.microsoft.com/download/5/D/8/5D8C65CB-C849-4025-8E95-C3966CAFD8AE/vcredist_x64.exe", "/q")]},
    "vcrun2022": {"name": "the Visual C++ 2015-2022 redistributable", "maker": MS, "size": "40 MB",
                  "installed": "Microsoft Visual C++ 2015-2022 Redistributable",
                  "files": [("https://aka.ms/vc14/vc_redist.x86.exe", "/install /quiet /norestart"),
                            ("https://aka.ms/vc14/vc_redist.x64.exe", "/install /quiet /norestart")]},
    "physx": {"name": "NVIDIA PhysX System Software", "maker": "NVIDIA Corporation", "size": "27 MB",
              "installed": "NVIDIA PhysX",
              "files": [("https://us.download.nvidia.com/Windows/9.21.0713/PhysX_9.21.0713_SystemSoftware.exe", "")]},
    "dotnet35": {"name": ".NET Framework 3.5", "maker": MS, "size": "Windows Update",
                 "installed": None, "files": []},  # a Windows feature: switched on by DISM, nothing downloaded here
}
VERBS = {"vcrun2005": "vcrun2005", "vcrun2008": "vcrun2008", "physx": "physx",
         **{v: "vcrun2022" for v in ("vcrun2015", "vcrun2017", "vcrun2019", "vcrun2022")},
         **{v: "dotnet35" for v in ("dotnet11", "dotnet20", "dotnet20sp2", "dotnet35")}}


def for_verbs(verbs) -> list[str]:
    """The installer runtimes behind a profile's winetricks verbs, in order, once each."""
    return list(dict.fromkeys(VERBS[v] for v in verbs if v in VERBS))


def installed(key: str) -> bool:
    if sys.platform != "win32":
        return True  # Linux: the loader's Wine prefix gets them by winetricks
    import winreg
    flag = {"dotnet35": (r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v3.5", "Install"),
            # the 2015+ runtime's own record (its uninstall name changes: 2015-2019, 2015-2022, v14); x86: arcade games are 32-bit
            # both: 32-bit games need x86, 64-bit ones (TMNT) x64
            "vcrun2022": [(r"SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x86", "Installed"),
                          (r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64", "Installed")]}.get(key)
    if flag:
        try:
            for path, value in flag if isinstance(flag, list) else [flag]:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                    if winreg.QueryValueEx(k, value)[0] != 1:
                        return False
            return True
        except OSError:
            return False
    want = RUNTIMES[key]["installed"].lower()
    for root in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                 r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                            if winreg.QueryValueEx(sub, "DisplayName")[0].lower().startswith(want):
                                return True
                    except OSError:
                        continue
        except OSError:
            continue
    return False


def uses_system_physx(game_dir: Path | None) -> bool:
    """Whether the game's programs import PhysXLoader.dll and it carries no PhysX engine of its own. The loader
    names PhysX for every game ("if the game needs them"), so its line alone is no reason to install it."""
    if not game_dir or not game_dir.is_dir():
        return True  # nothing to look at: keep the loader's word
    files = [f for f in list(game_dir.iterdir()) + list(game_dir.glob("*/*")) if f.is_file()]
    if any(f.name.lower() == "physxcore.dll" for f in files):
        return False
    return any(_contains(f, b"physxloader") for f in files if f.suffix.lower() in (".exe", ".dll", ".dlo"))


def _contains(path: Path, word: bytes) -> bool:
    """Whether the file holds word (any case), read 1 MB at a time: game DLLs can be large."""
    tail = b""
    with path.open("rb") as f:
        while block := f.read(1 << 20):
            if word in (tail + block).lower():
                return True
            tail = block[-(len(word) - 1):]
    return False


def missing(verbs, game_dir: Path | None = None) -> list[str]:
    """Installer runtimes the game needs and this PC lacks."""
    return [k for k in for_verbs(verbs) if not installed(k) and not (k == "physx" and not uses_system_physx(game_dir))]


_WAL_SAYS = "runtimes: install on this PC if the game needs them: "


def from_log(text: str) -> list[str]:
    """The verbs windowsarcadeloader reported as installer-only (it also finds them from the game's imports)."""
    line = next((l for l in text.splitlines() if _WAL_SAYS in l), "")
    return [part.split(":", 1)[0].strip() for part in line.split(_WAL_SAYS, 1)[-1].split("; ") if ":" in part]


def _record() -> Path:
    return data_home() / "runtime-needs.yaml"


def remembered(game: str) -> list[str]:
    import yaml
    f = _record()
    return list((yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get(game, [])) if f.is_file() else []


def remember(game: str, verbs: list[str]) -> None:
    """What a game's last run showed it needs, so the next start can offer it first."""
    import yaml
    f = _record()
    data = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}) if f.is_file() else {}
    if verbs and set(verbs) - set(data.get(game, [])):
        data[game] = sorted(set(data.get(game, [])) | set(verbs))
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(yaml.safe_dump(data), encoding="utf-8")


def signed_by(path: Path, maker: str) -> bool:
    """Windows' own check: a valid Authenticode signature whose certificate names the maker."""
    # the subject's O= field equal to the maker (not a longer name starting with it)
    ps = (f"$s = Get-AuthenticodeSignature -LiteralPath {ps_quote(path)}; "
          f"if ($s.Status -eq 'Valid' -and (($s.SignerCertificate.Subject -split ',\\s*') -ccontains {ps_quote('O=' + maker)})) {{ 'ok' }}")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    return out.stdout.strip() == "ok"


def _elevated(exe: str, args: str, log) -> int:
    """Runs exe as administrator (Windows asks the user) and waits; its exit code (-1: it never ran)."""
    arg = f" -ArgumentList {ps_quote(args)}" if args else ""
    # the installer's own folder as working directory: from the menu's child, RunAs failed with "path not found"
    where = str(Path(exe).parent) if Path(exe).is_absolute() else os.environ.get("SystemRoot", "C:\\Windows")
    ps = (f"try {{ $p = Start-Process -FilePath {ps_quote(exe)}{arg} -WorkingDirectory {ps_quote(where)} -Verb RunAs -Wait -PassThru "
          f"-ErrorAction Stop; exit $p.ExitCode }} catch {{ Write-Output \"$($_.Exception.Message) (in $PWD)\"; exit -1 }}")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, cwd=where)
    if out.stdout.strip() or out.stderr.strip():
        log(f"{Path(exe).name}: {(out.stdout + out.stderr).strip()}")
    return -1 if out.returncode in (-1, 0xFFFFFFFF) else out.returncode  # PowerShell's exit -1 arrives as 4294967295


def _file_log(line: str) -> None:
    path = data_home() / "logs" / "runtimes.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def install(key: str, log=_file_log) -> bool:
    """Download, check the maker's signature, install. True when it is installed afterwards."""
    rt = RUNTIMES[key]
    if key == "dotnet35":
        _elevated("dism.exe", "/online /enable-feature /featurename:NetFx3 /all /norestart", log)
        return installed(key)
    cache = data_home() / "downloads" / key
    cache.mkdir(parents=True, exist_ok=True)
    for url, args in rt["files"]:
        exe = cache / url.rsplit("/", 1)[-1]
        if not (exe.is_file() and signed_by(exe, rt["maker"])):  # a good earlier download is kept
            log(f"downloading {url}")
            r = subprocess.run(["curl", "-fL", "--retry", "3", "-o", str(exe), url], capture_output=True, text=True)
            if r.returncode == 35:  # a network that can't reach revocation servers: retry without that check;
                # the maker's signature below is still required before anything runs
                r = subprocess.run(["curl", "-fL", "--retry", "3", "-o", str(exe), url],
                                   env={**os.environ, **curl_env()}, capture_output=True, text=True)
            if r.returncode:
                log(f"download failed ({r.returncode}): {url} {r.stderr.strip()[-300:]}")
                return False
            if not signed_by(exe, rt["maker"]):
                exe.unlink(missing_ok=True)
                log(f"{exe.name} is not signed by {rt['maker']}: deleted, not run")
                return False
        code = _elevated(str(exe), args, log)
        log(f"{exe.name}: exit code {code}")
        if code == -1:
            return False
    ok = installed(key)
    log(f"{rt['name']}: {'installed' if ok else 'still not installed'}")
    return ok
