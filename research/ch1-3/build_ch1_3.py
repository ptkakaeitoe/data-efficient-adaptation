"""Build the Chapter 1-3 submission from the full paper.

Keeps the original package (styles, cover, footers, tables, references) and
replaces prose with research/ch1-3/content.json. Drops Chapter 3.11,
Chapters 4-5, and the appendices, and prunes the contents/table lists.
"""
import json, re, sys, zipfile
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "Data_Efficient_Adaptation_Paper.docx"
OUT = HERE.parent / "Data_Efficient_Adaptation_Ch1-3.docx"
content = json.loads((HERE / "content.json").read_text())

zin = zipfile.ZipFile(SRC)
doc = zin.read("word/document.xml").decode()
head, body, tail = re.match(r"(.*<w:body>)(.*)(</w:body>.*)", doc, re.S).groups()
items = re.findall(r"<w:p[ >].*?</w:p>|<w:p/>|<w:tbl>.*?</w:tbl>|<w:sectPr.*?</w:sectPr>", body, re.S)
assert "".join(items) == body, "unparsed body content"

text = lambda p: "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p)).strip()
style = lambda p: (re.search(r'<w:pStyle w:val="([^"]+)"', p) or [None, ""])[1]

def para_from(template, new_text):
    """Clone a single-run body paragraph and swap its text."""
    assert "<w:sectPr" not in template
    runs = re.findall(r"<w:r>.*?</w:r>", template, re.S)
    run = runs[0]
    run = re.sub(r"<w:t[^>]*>.*?</w:t>", f'<w:t xml:space="preserve">{escape(new_text)}</w:t>', run, count=1, flags=re.S)
    ppr = re.search(r"<w:pPr>.*?</w:pPr>", template, re.S).group(0)
    return f"<w:p>{ppr}{run}</w:p>"

DROP_H1 = ("Chapter 4", "Chapter 5", "Appendix")
DROP_H2 = ("3.11",)

out, kept_anchors = [], set()
section, dropping, pending_after_table, template = None, False, [], None
toc_items = []  # indexes into out for TOC/List-of-Tables entries

def flush_pending():
    global pending_after_table
    for t in pending_after_table:
        out.append(para_from(template, t))
    pending_after_table = []

for it in items:
    s = style(it) if it.startswith("<w:p") else ""
    t = text(it) if it.startswith("<w:p") else ""
    is_heading = s in ("Heading1", "Heading2")
    if it.startswith("<w:sectPr"):
        flush_pending(); out.append(it); continue
    if is_heading:
        flush_pending()
        if s == "Heading1":
            dropping = t.startswith(DROP_H1)
        elif not dropping:
            dropping = t.startswith(DROP_H2)
        if dropping and s == "Heading2" and not t.startswith(DROP_H2):
            pass
        if dropping:
            continue
        # re-enable after a dropped H2 when a new kept H2 appears
        section = t
        out.append(it)
        kept_anchors.update(re.findall(r'w:bookmarkStart w:id="\d+" w:name="([^"]+)"', it))
        if section in content:
            paras = content[section]
            # template = first old body paragraph in this section
            idx = items.index(it)
            template = next(p for p in items[idx + 1:] if p.startswith("<w:p") and style(p) == "" and text(p) and not text(p).startswith("Keywords"))
            if "[TABLE]" in paras:
                k = paras.index("[TABLE]")
                pre, pending_after_table = paras[:k], paras[k + 1:]
            else:
                pre, pending_after_table = paras, []
            for ptxt in pre:
                out.append(para_from(template, ptxt))
        continue
    if dropping:
        assert "<w:sectPr" not in it, "would drop a section break"
        continue
    if s in ("TOC1", "TOC2", "TableofFigures"):
        toc_items.append(len(out)); out.append(it); continue
    if section in content and it.startswith("<w:p") and s == "" and t and not t.startswith("Keywords"):
        assert "<w:sectPr" not in it, f"section break inside rewritten prose: {t[:60]}"
        continue  # old prose replaced
    if it.startswith("<w:tbl>"):
        out.append(it); continue
    out.append(it)
    if s == "Caption":
        kept_anchors.update(re.findall(r'w:name="([^"]+)"', it))
        flush_pending()
flush_pending()

# Prune contents / list-of-tables entries that point to removed headings.
removed = []
for i in toc_items:
    p = out[i]
    anchor = re.search(r'w:anchor="([^"]+)"', p).group(1)
    if anchor in kept_anchors:
        continue
    removed.append(text(p))
    # find previous kept entry of the same list
    j = i - 1
    while j >= 0 and not (j in toc_items and out[j] is not None and re.search(r'w:anchor="([^"]+)"', out[j]).group(1) in kept_anchors):
        j -= 1
    carry = p[p.rfind("</w:hyperlink>") + len("</w:hyperlink>"):-len("</w:p>")]
    sect = re.search(r"<w:sectPr.*?</w:sectPr>", p, re.S)
    prev = out[j]
    if carry:
        prev = prev[:-len("</w:p>")] + carry + "</w:p>"
    if sect:
        prev = prev.replace("</w:pPr>", sect.group(0) + "</w:pPr>", 1)
    out[j] = prev
    out[i] = None
out = [p for p in out if p is not None]

new_doc = head + "".join(out) + tail
settings = zin.read("word/settings.xml").decode()
if "w:updateFields" not in settings:
    settings = re.sub(r"(<w:settings[^>]*>)", r'\1<w:updateFields w:val="true"/>', settings, count=1)

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zout:
    for info in zin.infolist():
        data = zin.read(info.filename)
        if info.filename == "word/document.xml":
            data = new_doc.encode()
        elif info.filename == "word/settings.xml":
            data = settings.encode()
        zout.writestr(info, data)

print("wrote", OUT)
print("removed list entries:", removed)

# Optional second pass: write cached page labels measured from a render.
labels_path = HERE / "page-labels.json"
if labels_path.exists():
    labels = json.loads(labels_path.read_text())
    z = zipfile.ZipFile(OUT); d = z.read("word/document.xml").decode()
    names = {}
    for m in re.finditer(r'<w:bookmarkStart w:id="\d+" w:name="([^"]+)"/>(.*?)<w:bookmarkEnd', d, re.S):
        names[m.group(1)] = text(m.group(2))
    def fix(m):
        lab = labels.get(names.get(m.group(2), ""))
        if not lab: return m.group(0)
        return m.group(1) + re.sub(r"(<w:t[^>]*>)[^<]*(</w:t>)", lambda t: t.group(1) + lab + t.group(2), m.group(3), count=1) + m.group(4)
    d2, n = re.subn(r'(PAGEREF (\S+) \\h </w:instrText></w:r><w:r>.*?fldCharType="separate"/></w:r>)(.*?)(<w:r><w:rPr>(?:(?!</w:r>).)*<w:fldChar w:fldCharType="end"/>)', fix, d, flags=re.S)
    tmp = OUT.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
        for info in z.infolist():
            zo.writestr(info, d2.encode() if info.filename == "word/document.xml" else z.read(info.filename))
    tmp.replace(OUT)
    print("page references updated:", n)
