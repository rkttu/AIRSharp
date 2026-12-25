"""Inspect and render the two real QuoteDesk documents in each UI."""
import argparse
import json
from pathlib import Path

import pypdfium2


def inspect(directory):
    verified=[]
    for name,total in (("original","136,950"),("revision","132,800")):
        file=directory/f"{name}-quote.pdf"
        pieces=[]
        with pypdfium2.PdfDocument(file) as pdf:
            for i,page in enumerate(pdf,1):
                layout=page.get_textpage()
                try:
                    pieces.append(layout.get_text_range())
                finally:
                    layout.close()
                page.render(scale=1.1).to_pil().save(directory/f"{name}-{i}.png")
            count=len(pdf)
        text="".join("".join(pieces).split())
        required=["견적서","가온테크","모아컴퍼니","Q-2026-001","장비구축","기술지원","2026-12-25","2027-01-24",total]
        missing=[word for word in required if word not in text]
        (directory/f"{name}-quote.txt").write_text("\n".join(pieces),encoding="utf8")
        verified.append(dict(file=file.name,pages=count,total=total,missing=missing))
    (directory/"print-proof.json").write_text(json.dumps(verified,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(verified)
    return all(row["pages"]==1 and not row["missing"] for row in verified)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    raise SystemExit(0 if inspect(p.parse_args().folder) else 1)
