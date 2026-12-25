"""Collect independent, raw HTML candidates with the predeclared Codex CLI profile."""
from pathlib import Path
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import shutil
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"library-economics"))
from run import infer

SPEC = ROOT/"specs/009-quote-app-study"
MODES=("conversation","speckit")
NARRATIVE = """Windows에서 브라우저로 이용하는 한국어 견적서 화면을 작성합니다.
공급자, 거래처, 견적번호, 발행일과 유효기간 및 여러 품목을 입력합니다. 각 품목은 이름, 단가, 수량을 편집합니다.
기존 계산 API를 이용해 회원 등급 할인, 쿠폰, 배송비와 부가세, 품목별 금액과 최종 합계를 표시합니다.
서버에 발행 견적을 저장하고 목록에서 열 수 있게 합니다. 복제와 수정본 발행을 지원합니다. 기존 발행본과 가격은 보존합니다.
샘플 데이터 버튼, 오류와 저장 상태, 인쇄 및 PDF에 쓰는 한국어 인쇄 레이아웃을 만듭니다.
첫 버전에서는 신규 및 수정·복제 발행에 정책 1을 사용합니다. 정책 1 VIP는 10%입니다.
유효기간·품목과 잘못된 금액의 오류를 이해하기 쉽게 알립니다. 브라우저가 로드한 기록을 새 정책으로 다시 계산하지 않습니다."""
CHANGE = """새 견적의 현재 할인 정책을 1에서 2로 변경합니다. 정책 2에서 VIP 할인율은 15%입니다.
정책 1에서 발행한 기존 문서 및 가격과 해당 문서의 표시 정책은 보존합니다.
새 문서, 이전 문서에서 만든 복제와 수정본을 발행할 때 정책 2를 보내야 합니다.
기존 API, DOM ID, 저장·검증·인쇄 기능을 그대로 사용할 수 있게 합니다."""
OUTPUT = """구현 HTML 원문 하나만 반환합니다. Markdown 울타리와 설명 및 도구 호출을 사용하지 않습니다.
화면 자체에는 외부 스크립트, 이미지나 스타일 URL을 쓰지 않습니다. 로컬 HTTP 호스트가 API를 제공합니다.
API 외에는 브라우저 측 저장 기능에 의존하지 않습니다. 스크립트는 매 입력값을 텍스트 또는 DOM 안전 API로 표시합니다.
HTML은 doctype, head와 body 및 자체 JS와 CSS를 포함합니다."""


def contents(name):
    return (SPEC/name).read_text(encoding="utf8")


def build_prompt(mode, phase, previous=None, feedback=None):
    if mode=="conversation":
        task=NARRATIVE if phase=="new" else CHANGE
    else:
        task=("Spec Kit의 다음 명세, 계획, 작업을 구현 조건으로 적용합니다. 이번 결과에는 화면만 포함합니다.\n\n"
              +contents("spec.md")+"\n"+contents("plan.md")+"\n"+contents("tasks.md"))
        task+=("\n\n현재 스프린트: 초기 견적 화면(할인 정책 1) 구현." if phase=="new" else
               "\n\n현재 스프린트: AC-905와 T004의 변경 구현.\n"+CHANGE)
    prompt=OUTPUT+"\n\n"+task+"\n\n"+contents("ui-contract.md")
    if previous is not None:
        prompt += "\n\n수정할 현재 HTML 원문\n"+previous
    if feedback:
        prompt += "\n\n직전 후보에서 재현한 검증 결과\n"+feedback
    return prompt+"\n"


def collect(output,mode,phase,attempt,feedback):
    base=output/mode/phase/f"try-{attempt}"
    source=output/mode/"accepted-new.html"
    previous=source.read_text(encoding="utf-8") if phase=="edit" else None
    if feedback:
        rejected=output/mode/phase/"try-1/response.txt"
        old=rejected.read_text(encoding="utf-8") if rejected.exists() else ""
        feedback=feedback+"\n\n직전 후보 HTML\n"+old
    text=build_prompt(mode,phase,previous,feedback)
    answer,stats=infer(base,text)
    if not answer or stats["exit"] or stats["unexpectedTools"] or stats["messages"]!=1:
        print(f"{mode} {phase}: rejected by inference protocol ({stats['exit']})",flush=True)
        return
    if not answer.strip().lower().startswith("<!doctype html"):
        print(f"{mode} {phase}: expected a raw HTML document",flush=True)
        return
    shutil.copyfile(base/"response.txt",base/"index.html")
    print(f"{mode} {phase}: thread {stats['threadId']}, {stats['seconds']:.1f} s",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=["new","edit"])
    parser.add_argument("output",type=Path)
    parser.add_argument("--mode",choices=MODES)
    parser.add_argument("--attempt",type=int,choices=[1,2],default=1)
    parser.add_argument("--feedback")
    args=parser.parse_args()
    with ThreadPoolExecutor(max_workers=2) as executor:
        list(executor.map(lambda mode:collect(args.output.resolve(),mode,args.phase,args.attempt,args.feedback),
                          [args.mode] if args.mode else MODES))
