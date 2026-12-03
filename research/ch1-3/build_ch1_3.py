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

FIG_DIR = HERE / "figures"
figures = []  # (rid, media name, png bytes)
CAPTION_PPR = ('<w:pPr><w:ind w:firstLine="0"/><w:jc w:val="center"/><w:pStyle w:val="Caption"/><w:keepLines/>'
               '<w:spacing w:before="60" w:after="240" w:line="264" w:lineRule="auto"/><w:outlineLvl w:val="9"/></w:pPr>')
CAPTION_RPR = '<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="Times New Roman"/><w:b/><w:color w:val="000000"/><w:sz w:val="22"/></w:rPr>'

def figure_xml(spec):
    import struct
    name, caption = spec.split("|", 1)
    data = (FIG_DIR / f"{name}.png").read_bytes()
    w, h = struct.unpack(">II", data[16:24])
    n = len(figures) + 1
    rid, media = f"rIdFig{n}", f"fig{n}_{name}.png"
    figures.append((rid, media, data))
    cx = min(int(5.2 * 914400), int(w / 300 * 914400)); cy = int(cx * h / w)
    pic = (f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
           f'<wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr id="{9000+n}" name="{media}" descr="{escape(caption)}"/><wp:cNvGraphicFramePr/>'
           '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
           f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="0" name="{media}"/><pic:cNvPicPr/></pic:nvPicPr>'
           f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
           f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
           '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')
    img_p = ('<w:p><w:pPr><w:keepNext/><w:ind w:firstLine="0"/><w:jc w:val="center"/><w:spacing w:before="240" w:after="0"/></w:pPr>' + pic + '</w:p>')
    cap_p = f'<w:p>{CAPTION_PPR}<w:r>{CAPTION_RPR}<w:t xml:space="preserve">{escape(caption)}</w:t></w:r></w:p>'
    return img_p + cap_p

def para_from(template, new_text):
    """Clone a single-run body paragraph and swap its text (or emit a figure)."""
    if new_text.startswith("[FIG:"):
        return figure_xml(new_text[5:-1])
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

new_doc = (head + "".join(out) + tail).replace(">List of Tables<", ">List of Tables and Figures<")
# Tables describe the method only: no dataset counts, IDs or results.
CELL_TEXT = {
    "40 original QA examples": "Limited original questions",
    "Same 40 originals plus 72 paraphrases": "Limited originals plus their paraphrases",
    "50% original / 50% variant branch per draw": "Original or paraphrase, equal chance per draw",
    "160 original QA examples": "All original training questions",
    "262,144 input tokens / 256 updates": "Same input-token budget for every condition",
    "Rank 8; scale 16; dropout 0; 460,800 trainable parameters": "LoRA on query and value layers",
    "17, 42, 2026": "Same fixed seeds for every condition",
    "Budget / updates": "Training budget",
    "512 tokens / 2 blocks": "Fixed block length and batch size",
    "Nominal learning rate": "Learning rate",
    "0.0001": "Warm-up, then cosine decay",
    "Final adapter; greedy; maximum 32 new tokens": "Final adapter; greedy decoding; short answers",
}
def fix_table(tbl):
    rows = re.findall(r"<w:tr[ >].*?</w:tr>", tbl, re.S)
    for r in rows:
        if re.search(r"<w:t[^>]*>(Protocol|Dataset)</w:t>", r):
            tbl = tbl.replace(r, "")
    for old_t, new_t in CELL_TEXT.items():
        tbl = tbl.replace(f">{old_t}<", f">{escape(new_t)}<")
    # body cells left-aligned (header row keeps its alignment)
    first = re.search(r"<w:tr[ >].*?</w:tr>", tbl, re.S).end()
    return tbl[:first] + tbl[first:].replace('<w:jc w:val="center"/>', '<w:jc w:val="left"/>')
new_doc = re.sub(r"<w:tbl>.*?</w:tbl>", lambda m: fix_table(m.group(0)), new_doc, flags=re.S)
# References in APA 7 (author initials, sentence-case titles, italic sources).
APA = json.loads((HERE / "references_apa.json").read_text())
def apa_para(m):
    p = m.group(0)
    t = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p))
    key = next((k for k in APA if t.startswith(k)), None)
    if not key:
        return p
    run = re.search(r"<w:r>.*?</w:r>", p, re.S).group(0)
    rpr = re.search(r"<w:rPr>.*?</w:rPr>", run, re.S).group(0)
    rpr_i = rpr.replace("</w:rPr>", "<w:i/></w:rPr>")
    runs = "".join(f'<w:r>{rpr_i if k % 2 else rpr}<w:t xml:space="preserve">{escape(seg)}</w:t></w:r>'
                   for k, seg in enumerate(APA[key].split("*")) if seg)
    APA_USED.add(key)
    return p[:p.index("<w:r>")] + runs + "</w:p>"
APA_USED = set()
new_doc = re.sub(r"<w:p>(?:(?!</w:p>).)*?</w:p>", apa_para, new_doc, flags=re.S)
assert APA_USED == set(APA), set(APA) - APA_USED
# Keep the paragraph: it holds the cover's section break. Remove only its text run.
new_doc, n_cut = re.subn(r'<w:r>(?:(?!</w:r>).)*?<w:t>Local controlled experiment with machine derived reference labels</w:t></w:r>', '', new_doc, flags=re.S)
assert n_cut == 1, n_cut
# Cover: keep the ID number, drop the "Student ID" label.
assert "<w:t>Paing Thukha     Student ID 6708371</w:t>" in new_doc
new_doc = new_doc.replace("<w:t>Paing Thukha     Student ID 6708371</w:t>", "<w:t xml:space=\"preserve\">Paing Thukha     6708371</w:t>")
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
        elif info.filename == "word/_rels/document.xml.rels":
            rels = "".join(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/{m}"/>' for rid, m, _ in figures)
            data = data.decode().replace("</Relationships>", rels + "</Relationships>").encode()
        zout.writestr(info, data)
    for _, m, png in figures:
        zout.writestr(f"word/media/{m}", png)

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
