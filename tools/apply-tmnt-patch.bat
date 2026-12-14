@echo off
rem Usage: apply-tmnt-patch.bat "<TMNT game folder>"
rem Applies windowsarcadeloader's TMNT direct-input patch (GPL-3.0). Originals kept as *.wal-original.
setlocal
set "G=%~1"
set "T=%~dp0"
set "M=%G%\TMNT_Data\Managed"
if not exist "%M%\Assembly-CSharp.dll" (echo Not a TMNT folder: %G% & exit /b 1)
copy /y "%T%WAL.DirectInput.dll" "%M%\WAL.DirectInput.dll" >nul
"%T%PatchAssembly.exe" "%M%\Assembly-CSharp.dll" "%M%\Assembly-CSharp.dll.wal-original" "%M%\WAL.DirectInput.dll" || exit /b 1
set "P=%G%\BepInEx\plugins"
if exist "%P%\WALInput.dll" (
  if not exist "%P%\WALInput.dll.wal-original" copy "%P%\WALInput.dll" "%P%\WALInput.dll.wal-original" >nul
  move /y "%P%\WALInput.dll" "%P%\WALInput.dll.wal-disabled" >nul
)
if exist "%P%\TMNTTPPlugin.dll" "%T%PatchTmntTP.exe" "%P%\TMNTTPPlugin.dll" "%P%\TMNTTPPlugin.dll.wal-original" || exit /b 1
echo TMNT patched.
