#!/usr/bin/env bash
set -euo pipefail

# Run one case per transient unit. The command inside this unit checks the applied cgroup limits.
if [[ "${1:-}" != "--in-unit" ]]; then
    [[ "$#" == 4 || "$#" == 6 ]] || exit 125
    IFS= read -r nonce < /proc/sys/kernel/random/uuid
    options=()
    if [[ "$#" == 4 ]]; then options+=(--quiet); fi
    if [[ -n "${AIRSHARP_ISOLATION_UNIT:-}" ]]; then
        [[ "$AIRSHARP_ISOLATION_UNIT" =~ ^airsharp-study-[a-f0-9]{32}\.service$ ]] || exit 125
        options+=("--unit=$AIRSHARP_ISOLATION_UNIT")
    fi
    export LC_ALL=C
    exec /usr/bin/systemd-run --user --wait --pipe --collect "${options[@]}" \
        --property=MemoryMax=256M --property=MemorySwapMax=0 --property=TasksMax=32 \
        --property=RuntimeMaxSec=2s --property=NoNewPrivileges=yes \
        --property="RuntimeDirectory=airsharp-case-$nonce" --property=RuntimeDirectoryMode=0700 \
        /bin/bash "${BASH_SOURCE[0]}" --in-unit "$@"
fi
shift
[[ "$#" == 4 || "$#" == 6 ]] || exit 125
runner="$1"
module="$2"
method="$3"
payload="$4"
mounts=()
asset_hash=""
if [[ "$#" == 6 ]]; then
    assets="$5"
    asset_hash="$6"
    [[ "$asset_hash" =~ ^[0-9a-f]{64}$ && -r "$assets/assets.json" ]] || exit 125
fi

IFS=: read -r hierarchy controllers group < /proc/self/cgroup
[[ "$hierarchy" == 0 && -z "$controllers" && "$group" == /* ]] || exit 125
limits="/sys/fs/cgroup$group"
[[ "$(<"$limits/memory.max")" == 268435456 &&
   "$(<"$limits/memory.swap.max")" == 0 &&
   "$(<"$limits/pids.max")" == 32 ]] || exit 125

runtime="/usr/lib/dotnet/shared/Microsoft.NETCore.App/10.0.15"
[[ -x /usr/lib/dotnet/dotnet && -f "$runtime/libcoreclr.so" && -r "$runner/AIRSharp.SandboxRunner.dll" &&
   -r "$runner/AIRSharp.SandboxRunner.runtimeconfig.json" && -r "$runner/AIRSharp.SandboxRunner.deps.json" &&
   ( "$module" == reference || -r "$module" ) ]] || exit 125
parent_network="$(/usr/bin/readlink /proc/self/ns/net)"
[[ -n "$parent_network" ]] || exit 125
[[ -d "${RUNTIME_DIRECTORY:-}" ]] || exit 125

# Keep the guest's bind mount off the staging tree so WSL cannot retain a host file handle at publication.
sandbox_module="$RUNTIME_DIRECTORY/module.dll"
guest_module="/work/module.dll"
if [[ "$module" == reference && "$#" == 6 ]]; then
    guest_module="/work/reference"
else
    /usr/bin/cp -- "$module" "$sandbox_module"
    mounts+=(--ro-bind "$sandbox_module" "$guest_module")
fi
if [[ "$#" == 6 ]]; then
    /usr/bin/cp -r -- "$assets" "$RUNTIME_DIRECTORY/assets"
    mounts+=(--ro-bind "$RUNTIME_DIRECTORY/assets" /assets)
fi

# Mount only the pinned runtime, its Linux shared libraries, the runner, and the verified DLL.
exec /usr/bin/bwrap --unshare-all --die-with-parent --new-session --clearenv \
    --cap-drop ALL --uid 65534 --gid 65534 --proc /proc --dev /dev --tmpfs /tmp \
    --ro-bind /usr/lib/x86_64-linux-gnu /usr/lib/x86_64-linux-gnu \
    --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --ro-bind /usr/lib64 /usr/lib64 \
    --ro-bind /usr/bin/dash /bin/sh --ro-bind /usr/bin/readlink /bin/readlink \
    --ro-bind /usr/lib/dotnet/dotnet /dotnet/dotnet \
    --ro-bind /usr/lib/dotnet/host/fxr/10.0.15 /dotnet/host/fxr/10.0.15 \
    --ro-bind "$runtime" /dotnet/shared/Microsoft.NETCore.App/10.0.15 \
    --ro-bind "$runner/AIRSharp.SandboxRunner.dll" /runner/AIRSharp.SandboxRunner.dll \
    --ro-bind "$runner/AIRSharp.SandboxRunner.runtimeconfig.json" /runner/AIRSharp.SandboxRunner.runtimeconfig.json \
    --ro-bind "$runner/AIRSharp.SandboxRunner.deps.json" /runner/AIRSharp.SandboxRunner.deps.json \
    --dir /work "${mounts[@]}" --chdir /work \
    --setenv AIRSHARP_SANDBOX 1 --setenv DOTNET_EnableDiagnostics 0 \
    --setenv AIRSHARP_ASSET_HASH "$asset_hash" \
    --setenv DOTNET_SYSTEM_GLOBALIZATION_INVARIANT 1 --setenv DOTNET_PROCESSOR_COUNT 2 \
    -- /bin/sh -eu -c '
        actual_network="$(/bin/readlink /proc/self/ns/net)"
        [ -n "$actual_network" ] && [ "$actual_network" != "$1" ] || exit 125
        shift
        exec /dotnet/dotnet --fx-version 10.0.15 /runner/AIRSharp.SandboxRunner.dll "$@"
    ' air-sandbox "$parent_network" "$guest_module" "$method" "$payload"
