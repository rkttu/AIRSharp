#!/usr/bin/env bash
set -euo pipefail

if [[ "${1:-}" != "--in-unit" ]]; then
    [[ "$#" == 3 ]] || exit 125
    IFS= read -r nonce < /proc/sys/kernel/random/uuid
    exec /usr/bin/systemd-run --user --wait --pipe --collect --quiet \
        --property=MemoryMax=256M --property=MemorySwapMax=0 --property=TasksMax=32 \
        --property=RuntimeMaxSec=8s --property=NoNewPrivileges=yes \
        --property="RuntimeDirectory=airsharp-wasm-$nonce" --property=RuntimeDirectoryMode=0700 \
        /bin/bash "${BASH_SOURCE[0]}" --in-unit "$@"
fi
shift
[[ "$#" == 3 && "$(/usr/bin/uname -m)" == x86_64 ]] || exit 125
runner="$1"
module="$2"
request="$3"
IFS=: read -r hierarchy controllers group < /proc/self/cgroup
[[ "$hierarchy" == 0 && -z "$controllers" && "$group" == /* ]] || exit 125
limits="/sys/fs/cgroup$group"
[[ "$(<"$limits/memory.max")" == 268435456 &&
   "$(<"$limits/memory.swap.max")" == 0 &&
   "$(<"$limits/pids.max")" == 32 ]] || exit 125

runtime="/usr/lib/dotnet/shared/Microsoft.NETCore.App/10.0.15"
native="$runner/runtimes/linux-x64/native/libwasmtime.so"
[[ -x /usr/lib/dotnet/dotnet && -f "$runtime/libcoreclr.so" &&
   -r "$runner/AIRSharp.WasmRunner.dll" && -r "$runner/AIRSharp.WasmRunner.runtimeconfig.json" &&
   -r "$runner/AIRSharp.WasmRunner.deps.json" && -r "$runner/Wasmtime.Dotnet.dll" && -r "$native" &&
   -r "$module" && -r "$request" && -d "${RUNTIME_DIRECTORY:-}" ]] || exit 125
parent_network="$(/usr/bin/readlink /proc/self/ns/net)"
[[ -n "$parent_network" ]] || exit 125
/usr/bin/cp -- "$module" "$RUNTIME_DIRECTORY/module.wasm"
/usr/bin/cp -- "$request" "$RUNTIME_DIRECTORY/request.json"

exec /usr/bin/bwrap --unshare-all --die-with-parent --new-session --clearenv \
    --cap-drop ALL --uid 65534 --gid 65534 --proc /proc --dev /dev --tmpfs /tmp \
    --ro-bind /usr/lib/x86_64-linux-gnu /usr/lib/x86_64-linux-gnu \
    --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --ro-bind /usr/lib64 /usr/lib64 \
    --ro-bind /usr/bin/dash /bin/sh --ro-bind /usr/bin/readlink /bin/readlink \
    --ro-bind /usr/lib/dotnet/dotnet /dotnet/dotnet \
    --ro-bind /usr/lib/dotnet/host/fxr/10.0.15 /dotnet/host/fxr/10.0.15 \
    --ro-bind "$runtime" /dotnet/shared/Microsoft.NETCore.App/10.0.15 \
    --ro-bind "$runner/AIRSharp.WasmRunner.dll" /runner/AIRSharp.WasmRunner.dll \
    --ro-bind "$runner/AIRSharp.WasmRunner.runtimeconfig.json" /runner/AIRSharp.WasmRunner.runtimeconfig.json \
    --ro-bind "$runner/AIRSharp.WasmRunner.deps.json" /runner/AIRSharp.WasmRunner.deps.json \
    --ro-bind "$runner/Wasmtime.Dotnet.dll" /runner/Wasmtime.Dotnet.dll \
    --ro-bind "$native" /runner/runtimes/linux-x64/native/libwasmtime.so \
    --ro-bind "$RUNTIME_DIRECTORY/module.wasm" /work/module.wasm \
    --ro-bind "$RUNTIME_DIRECTORY/request.json" /work/request.json --chdir /work \
    --setenv AIRSHARP_WASM_SANDBOX 1 --setenv DOTNET_EnableDiagnostics 0 \
    --setenv DOTNET_SYSTEM_GLOBALIZATION_INVARIANT 1 --setenv DOTNET_PROCESSOR_COUNT 2 \
    -- /bin/sh -eu -c '
        current="$(/bin/readlink /proc/self/ns/net)"
        [ -n "$current" ] && [ "$current" != "$1" ] || exit 125
        exec /dotnet/dotnet --fx-version 10.0.15 /runner/AIRSharp.WasmRunner.dll /work/module.wasm /work/request.json
    ' wasm-sandbox "$parent_network"
