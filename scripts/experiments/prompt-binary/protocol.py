"""Freeze the 005 protocol and run independent Codex sessions through the prior harness."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
FEATURE = ROOT / "specs/005-prompt-binary-reproducibility"
PREVIOUS = ROOT / "artifacts/prompt-study-20261225"
CORE = ROOT / "src/AIRSharp.Cli/bin/Release/net10.0"
BINARIES = [CORE / p for p in ("air.exe", "air.dll", "AIRSharp.Backend.Cil.dll",
    "AIRSharp.Core.dll", "AIRSharp.Validation.dll", "AIRSharp.Encoding.Json.dll")]
BINARIES.append(ROOT / "src/AIRSharp.SandboxRunner/bin/Release/net10.0/AIRSharp.SandboxRunner.dll")
BINARIES.append(ROOT / "scripts/run-isolated.sh")
BINARIES.append(Path(__file__).parent / "bin/Release/net10.0/AirStudyProbe.dll")
SCHEMA = ROOT / "specs/001-air-core/contracts/air-core.schema.json"
FLAGS_PREFIX = """AIRSharp Core 0.1 후보를 작성하세요. 응답 전체는 JSON 객체 하나여야 합니다.
마크다운 코드 울타리, 설명, 도구 호출을 사용하지 마세요.
고정 공개 시그니처는 moduleId=order_study, 함수 하나의 id=order_total 및 name=OrderTotal, 매개변수 amount:i32, member:bool, coupon:bool 순서, 반환 i32, effects=[]입니다.
동일 함수에서 노드 ID가 중복되면 안 됩니다. 제공한 스키마의 닫힌 문법만 사용합니다. add/sub/mul은 checked이며 해당 산술을 쓰는 함수에는 overflow 실패 선언이 필요합니다. 예제 답안이나 기대값은 제공하지 않습니다.

"""


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def previous_module(name):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(PREVIOUS))
    spec = importlib.util.spec_from_file_location(name, PREVIOUS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_locked(protocol):
    for path, expected in protocol["lockedFiles"].items():
        if sha(ROOT / path) != expected:
            raise RuntimeError(f"Frozen input or tool changed: {path}")
    if any(not (ROOT / f).is_file() for f in protocol["lockedFiles"]):
        raise RuntimeError("Frozen path missing.")


def freeze(output):
    source = FEATURE / "order-rules.ko.txt"
    base = source.read_text(encoding="utf-8").strip()
    approved = read(FEATURE / "paraphrases.ko.json")
    assert len(approved) == len(set(approved)) == 20 and base not in approved
    fixed = FLAGS_PREFIX + SCHEMA.read_text(encoding="utf-8") + "\n업무 요청\n"
    (output / "fixed-instructions.txt").write_bytes(fixed.encode("utf-8"))
    trials = [dict(id=f"R{i:02}", group="repeat", prompt=base) for i in range(1, 21)]
    trials.extend(dict(id=f"P{i:02}", group="paraphrase", prompt=text) for i, text in enumerate(approved, 1))
    random.Random(20261226).shuffle(trials)

    for position, trial in enumerate(trials, 1):
        folder = output / "trials" / trial["id"]
        folder.mkdir(parents=True)
        prompt = folder / "prompt.txt"
        prompt.write_bytes((fixed + trial["prompt"]).encode("utf-8"))
        trial.update(schedulePosition=position, promptSha256=sha(prompt))
    locked = [source, SCHEMA, FEATURE / "metrics.md", FEATURE / "spec.md", FEATURE / "paraphrases.ko.json",
              PREVIOUS / "infer.py", PREVIOUS / "verify.py", *BINARIES, *sorted((FEATURE / "fixtures").glob("*.json"))]
    locked += list(sorted(path for path in Path(__file__).resolve().parent.iterdir()
                          if path.is_file() and path.suffix in {".py", ".cs", ".csproj", ".json"}))
    infer = previous_module("infer")
    document = dict(baseCompilerCommit="270e3dd", model=infer.MODEL, reasoningEffort=infer.EFFORT,
        flags=infer.FLAGS, codexVersion=subprocess.check_output(["codex", "--version"], encoding="utf8").strip(),
        shuffleSeed=20261226, expectedCaseCount=80, controlBuilds=20, measuredAttemptsPerArm=20,
        lockedFiles={path.relative_to(ROOT).as_posix(): sha(path) for path in locked}, trials=trials)
    target = output / "protocol.json"
    write(target, document)
    if not (FEATURE / "experiment-lock.json").exists():
        shutil.copyfile(target, FEATURE / "experiment-lock.json")


def infer(output):
    protocol = read(output / "protocol.json")
    check_locked(protocol)
    assert sha(output / "protocol.json") == sha(FEATURE / "experiment-lock.json")
    subprocess.run(["git", "ls-files", "--error-unmatch", str(FEATURE / "experiment-lock.json")],
                   cwd=ROOT, check=True, capture_output=True)
    frozen_infer = previous_module("infer")
    if protocol["flags"] != frozen_infer.FLAGS:
        raise RuntimeError("Model settings changed.")
    frozen_infer.HERE = output
    frozen_infer.run(4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["freeze", "infer"])
    parser.add_argument("output", type=Path)
    arg = parser.parse_args()
    (freeze if arg.phase == "freeze" else infer)(arg.output.resolve())
