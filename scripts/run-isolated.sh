#!/usr/bin/env bash
set -euo pipefail

# Run one case per transient unit. The command inside this unit checks the applied cgroup limits.
if [[ "${1:-}" != "--in-unit" ]]; then
    [[ "$#" == 4 ]] || exit 125
    IFS= read -r nonce < /proc/sys/kernel/random/uuid
    exec /usr/bin/systemd-run --user --wait --pipe --collect --quiet \
        --property=MemoryMax=256M --property=MemorySwapMax=0 --property=TasksMax=32 \
        --property=RuntimeMaxSec=2s --property=NoNewPrivileges=yes \
        --property="RuntimeDirectory=airsharp-case-$nonce" --property=RuntimeDirectoryMode=0700 \
        /bin/bash "${BASH_SOURCE[0]}" --in-unit "$@"
fi
shift
[[ "$#" == 4 ]] || exit 125
runner="$1"
module="$2"
method="$3"
payload="$4"

IFS=: read -r hierarchy controllers group < /proc/self/cgroup
[[ "$hierarchy" == 0 && -z "$controllers" && "$group" == /* ]] || exit 125
limits="/sys/fs/cgroup$group"
[[ "$(<"$limits/memory.max")" == 268435456 &&
   "$(<"$limits/memory.swap.max")" == 0 &&
   "$(<"$limits/pids.max")" == 32 ]] || exit 125

runtime="/usr/lib/dotnet/shared/Microsoft.NETCore.App/10.0.15"
[[ -x /usr/lib/dotnet/dotnet && -f "$runtime/libcoreclr.so" && -r "$runner/AIRSharp.SandboxRunner.dll" &&
   -r "$runner/AIRSharp.SandboxRunner.runtimeconfig.json" && -r "$runner/AIRSharp.SandboxRunner.deps.json" &&
   -r "$module" ]] || exit 125
parent_network="$(/usr/bin/readlink /proc/self/ns/net)"
[[ -n "$parent_network" ]] || exit 125
[[ -d "${RUNTIME_DIRECTORY:-}" ]] || exit 125

# Keep the guest's bind mount off the staging tree so WSL cannot retain a host file handle at publication.
sandbox_module="$RUNTIME_DIRECTORY/module.dll"
/usr/bin/cp -- "$module" "$sandbox_module"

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
    --ro-bind "$sandbox_module" /work/module.dll --chdir /work \
    --setenv AIRSHARP_SANDBOX 1 --setenv DOTNET_EnableDiagnostics 0 \
    --setenv DOTNET_SYSTEM_GLOBALIZATION_INVARIANT 1 --setenv DOTNET_PROCESSOR_COUNT 2 \
    -- /bin/sh -eu -c '
        actual_network="$(/bin/readlink /proc/self/ns/net)"
        [ -n "$actual_network" ] && [ "$actual_network" != "$1" ] || exit 125
        shift
        exec /dotnet/dotnet --fx-version 10.0.15 /runner/AIRSharp.SandboxRunner.dll /work/module.dll "$@"
    ' air-sandbox "$parent_network" "$method" "$payload"
