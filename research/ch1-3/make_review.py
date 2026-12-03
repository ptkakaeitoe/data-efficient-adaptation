"""Write review.html: every section's new text and figures, with the old text folded underneath."""
import html, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
new = json.loads((HERE / "content.json").read_text())
old = json.loads((HERE / "content.v1.json").read_text())
wc = lambda ps: sum(len(p.split()) for p in ps if not p.startswith("["))


def render(ps):
    out = []
    for p in ps:
        if p.startswith("[FIG:"):
            f, c = p[5:-1].split("|", 1)
            out.append(f'<figure><img src="figures/{f}.png" alt=""><figcaption>{html.escape(c)}</figcaption></figure>')
        elif p == "[TABLE]":
            out.append('<p class="tbl">Table stays as before (unchanged)</p>')
        else:
            out.append(f"<p>{html.escape(p)}</p>")
    return "".join(out)


toc, secs = [], []
for i, (k, ps) in enumerate(new.items()):
    top = k.startswith("Chapter") or k in ("Abstract", "Acknowledgements")
    toc.append(f'<a href="#s{i}" class="{"top" if top else ""}">{html.escape(k)}</a>')
    secs.append(
        f'<section id="s{i}"><div class="hd"><h2 class="{"h1" if top else ""}">{html.escape(k)}</h2>'
        f'<span class="wc">{wc(old[k])} → {wc(ps)} words</span></div>{render(ps)}'
        f'<details><summary>Show old text</summary>{render([p for p in old[k] if p != "[TABLE]"])}</details></section>')
tot_o, tot_n = sum(wc(v) for v in old.values()), sum(wc(v) for v in new.values())
nfig = sum(p.startswith("[FIG:") for v in new.values() for p in v)

CSS = """:root{--bg:#f2f2f2;--ink:#121212;--muted:#6b6b6b;--line:#dbdbdb;--accent:#2659f2}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 Inter,-apple-system,Helvetica,Arial,sans-serif}
nav{position:fixed;top:0;left:0;bottom:0;width:280px;overflow:auto;padding:28px 20px;border-right:1px solid var(--line)}
nav b{display:block;font-size:14px;margin-bottom:4px}nav .meta{font-size:12px;color:var(--muted);margin-bottom:20px}
nav a{display:block;font-size:13px;color:var(--muted);text-decoration:none;padding:3px 0 3px 12px}
nav a.top{color:var(--ink);font-weight:600;padding-left:0;margin-top:8px}nav a:hover{color:var(--accent)}
main{margin-left:280px;padding:28px 48px 120px;max-width:1000px}
section{padding:28px 0;border-bottom:1px solid var(--line)}.hd{display:flex;justify-content:space-between;align-items:baseline;gap:16px}
h2{font-size:18px;margin:0 0 12px}h2.h1{font-size:24px}.wc{font:12px ui-monospace,Menlo,monospace;color:var(--muted);white-space:nowrap}
p{margin:0 0 12px;max-width:72ch}.tbl{color:var(--muted);font-size:14px;border-left:2px solid var(--line);padding-left:12px}
figure{margin:16px 0 20px}img{max-width:100%;background:#fff;border:1px solid var(--line);border-radius:4px}
figcaption{font-size:13px;color:var(--muted);margin-top:6px}
details{margin-top:8px}summary{cursor:pointer;font-size:13px;color:var(--accent)}details p{color:var(--muted);font-size:14px}
@media (max-width:900px){nav{display:none}main{margin:0;padding:20px}}"""

(HERE / "review.html").write_text(
    f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    f"<title>Ch1–3 review</title><style>{CSS}</style></head><body>"
    f'<nav><b>Chapters 1–3 review</b><div class="meta">{tot_o} → {tot_n} words · {nfig} figures<br>PDF: Data_Efficient_Adaptation_Ch1-3.pdf</div>{"".join(toc)}</nav>'
    f'<main>{"".join(secs)}</main></body></html>')
print("review.html", tot_o, "->", tot_n, "words")
