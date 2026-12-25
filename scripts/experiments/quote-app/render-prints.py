"""Inspect the actual browser-printed documents and render their pages for visual review."""
import argparse
import json
from pathlib import Path

import pypdfium2


def check(folder, policy):
    evidence = []
    for suffix,total in (("original","145,200"),("revision","145,200" if policy==1 else "136,950")):
        path=folder/f"{suffix}-quote.pdf"
        contents=[]
        with pypdfium2.PdfDocument(path) as pdf:
            for i,page in enumerate(pdf):
                text=page.get_textpage().get_text_range()
                contents.append(text)
                bitmap=page.render(scale=1.3)
                bitmap.to_pil().save(folder/f"{suffix}-quote-page-{i+1}.png")
            pages=len(pdf)
        text="".join("".join(contents).split())
        terms=["견적서","가온테크","모아컴퍼니","Q-2026-001","장비구축","기술지원","2026-12-25","2027-01-24",total]
        missing=[term for term in terms if term not in text]
        evidence.append(dict(document=path.name,pages=pages,total=total,missing=missing))
        (folder/f"{suffix}-quote.txt").write_text("\n".join(contents),encoding="utf8",newline="\n")
    (folder/"pdf-review.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    for row in evidence:
        print(row)
    return all(not row["missing"] and row["pages"]==1 for row in evidence)


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("folder",type=Path)
    a.add_argument("policy",type=int,choices=[1,2])
    args=a.parse_args()
    raise SystemExit(0 if check(args.folder,args.policy) else 1)
