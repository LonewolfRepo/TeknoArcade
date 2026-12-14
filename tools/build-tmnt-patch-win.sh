#!/bin/sh
# Builds windowsarcadeloader's TMNT direct-input patch for native Windows (WAL's Windows
# Raw Thrills payload does not load the bridge itself). Needs mcs, curl, unzip.
# usage: tools/build-tmnt-patch-win.sh <windowsarcadeloader checkout> <out.zip>
set -eu
wal=$(cd "$1" && pwd); out=$(realpath -m "$2"); here=$(cd "$(dirname "$0")" && pwd)
src="$wal/tools/tmnt-direct-input"; tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
nuget=https://api.nuget.org/v3-flatcontainer
curl -sSL -o "$tmp/c.zip" $nuget/mono.cecil/0.11.6/mono.cecil.0.11.6.nupkg
curl -sSL -o "$tmp/r.zip" $nuget/microsoft.netframework.referenceassemblies.net20/1.0.3/microsoft.netframework.referenceassemblies.net20.1.0.3.nupkg
unzip -q "$tmp/c.zip" -d "$tmp/c"; unzip -q "$tmp/r.zip" -d "$tmp/r"
ref="$tmp/r/build/.NETFramework/v2.0"; mkdir "$tmp/out"; cd "$tmp/out"
cp "$tmp/c/lib/net40/Mono.Cecil.dll" "$here/apply-tmnt-patch.bat" "$wal/LICENSE" .
# TMNT's Unity runs .NET 2.0: the bridge must not reference a newer mscorlib.
mcs -target:library -nostdlib -noconfig -r:"$ref/mscorlib.dll" -r:"$ref/System.dll" -out:WAL.DirectInput.dll "$src/InputBridge.cs"
mcs -target:exe -r:Mono.Cecil.dll -out:PatchAssembly.exe "$src/PatchAssembly.cs"
mcs -target:exe -r:Mono.Cecil.dll -out:PatchTmntTP.exe "$src/PatchTmntTP.cs"
rm -f "$out"; zip -q "$out" *
echo "wrote $out"
