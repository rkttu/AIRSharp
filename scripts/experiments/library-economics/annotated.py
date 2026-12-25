"""Replay with the predeclared explicit JSON version-key annotation."""
from pathlib import Path
import runpy
import shutil

import protocol
import run

ORIGINAL = protocol.ROOT / "artifacts/library-economics-008"
annotation = ('\n최상위 JSON 키 세 개는 "schemaVersion", "moduleId", "functions"입니다. '
              '"schemaVersion" 값은 문자열 "0.1"입니다.')
for arm in "CD":
    protocol.FORMAT[arm] += annotation


def carry_prepared_inputs(destination):
    # Preserve the same compiled package bytes, lockfile, AIR library, corpus, and toolchain.
    for child in ORIGINAL.iterdir():
        if child.name in {"initial.json","results.json","prompts","protocol.json","trials","wasm-extra","wasm-extra.json"}:
            continue
        if child.is_dir():
            shutil.copytree(child,destination/child.name)
        else:
            shutil.copy2(child,destination/child.name)


if __name__=="__main__":
    # runpy creates a fresh module namespace, so replace the prep imported by that namespace.
    import harness
    harness.prep=carry_prepared_inputs
    runpy.run_path(str(Path(__file__).with_name("run.py")),run_name="__main__")
