"""Prepare Korean paraphrases in a separate Codex session."""
import hashlib
import importlib.util
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[3]
previous = root / "artifacts/prompt-study-20261225/infer.py"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("frozen_infer", previous)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.HERE = Path(sys.argv[1]).resolve()
folder = module.HERE / "trials/calibration"
folder.mkdir(parents=True)
rule = (root / "specs/005-prompt-binary-reproducibility/order-rules.ko.txt").read_text(encoding="utf-8").strip()
instruction = (
    "아래 한국어 요구사항을 의미가 정확히 같은 한국어 표현 20종으로 바꾸세요. "
    "각 표현은 원문 및 다른 표현과 달라야 합니다. 회원과 쿠폰 조합, 비양수 처리, i32 checked, "
    "모든 기준 구간과 경계의 포함 여부, 할인액, 중복 조건, 적용 순서 및 할인 후 배송비 기준을 그대로 유지하세요. "
    "구현이나 코드, 정답 예제는 없이 JSON 문자열 배열 하나만 출력하세요.\n\n"
)
data = (instruction + rule).encode("utf-8")
(folder / "prompt.txt").write_bytes(data)
row = module.infer_one(dict(id="calibration", group="preparation", promptSha256=hashlib.sha256(data).hexdigest()))
print(row["returncode"], row["messageCount"])
sys.exit(row["returncode"])
