"""Verify cached navigation, links, source preservation, and finalize PDF page labels."""
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E
from pypdf import PdfReader,PdfWriter
from hashlib import sha256
import json,re,sys
R=Path(__file__).resolve().parent
source=Path(sys.argv[1]);render=Path(sys.argv[2]);out=R/'Data_Efficient_Adaptation_Paper.docx'
N={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
W='{'+N['w']+'}'
def xml(path):return E.fromstring(ZipFile(path).read('word/document.xml'))
def text(p):return ''.join(p.xpath('.//w:t/text()',namespaces=N))
a=xml(source);b=xml(out)
# Compare every non-navigation body paragraph and every table cell verbatim.
ap=a.findall('w:body/w:p',N);bp=b.findall('w:body/w:p',N)
source_text=[]
for i,p in enumerate(ap):
    if i and text(ap[i-1]) in ('Table of Contents','List of Tables'):continue
    source_text.append(text(p))
final_text=[]
for p in bp:
    s=p.find('w:pPr/w:pStyle',N)
    if s is not None and s.get(W+'val') in ('TOC1','TOC2','TableofFigures'):continue
    final_text.append(text(p))
assert source_text==final_text,'Research paragraph text changed'
ac=[text(x) for x in a.xpath('//w:tbl/w:tr/w:tc',namespaces=N)]
bc=[text(x) for x in b.xpath('//w:tbl/w:tr/w:tc',namespaces=N)]
assert ac==bc,'Table contents changed'
assert len(b.findall('w:body/w:tbl',N))==9
# Every link and page-reference bookmark exists, and every caption is a named Caption.
bookmarks={x.get(W+'name') for x in b.xpath('//w:bookmarkStart',namespaces=N)}
links=b.xpath('//w:hyperlink[@w:anchor]',namespaces=N)
assert len(links)==50 and all(x.get(W+'anchor') in bookmarks for x in links)
assert len(b.xpath('//w:p[w:pPr/w:pStyle[@w:val="Caption"]]',namespaces=N))==9
codes=b.xpath('//w:instrText/text()',namespaces=N)
assert sum(x.strip().startswith('TOC ') for x in codes)==2
assert sum(x.strip().startswith('PAGEREF ') for x in codes)==50
assert len(b.xpath('//w:sectPr',namespaces=N))==3
with ZipFile(source) as z1,ZipFile(out) as z2:
    allowed={'word/document.xml','word/styles.xml','word/settings.xml','word/_rels/document.xml.rels','[Content_Types].xml'}
    unchanged=[n for n in z1.namelist() if n not in allowed]
    assert all(z1.read(n)==z2.read(n) for n in unchanged),'Unexpected package part changed'
# Locate each actual heading or caption on a full exact line, excluding dotted index lines.
pdf=PdfReader(render);targets=json.loads((R/'paper_work/formatting/targets.json').read_text())
labels=json.loads((R/'paper-format-pages.json').read_text());actual={};physical={}
for i,p in enumerate(pdf.pages):
    lines=[' '.join(s.split()) for s in p.extract_text().splitlines()]
    label=lines[0] if i else 'Cover'
    if i:assert re.fullmatch(r'[ivxlcdm]+|[0-9]+',label),label
    for t in targets['headings']+targets['captions']:
        if t in lines:actual[t]=label;physical[t]=i
assert actual==labels,{'expected':labels,'actual':actual}
for index,group in [(3,'headings'),(4,'captions')]:
    lines=[' '.join(s.split()) for s in pdf.pages[index].extract_text().splitlines()]
    annotations=[x.get_object() for x in pdf.pages[index].get('/Annots',[]) if x.get_object().get('/Subtype')=='/Link']
    annotations.sort(key=lambda a: -float(a['/Rect'][3]))
    assert len(annotations)==len(targets[group])
    for t,annotation in zip(targets[group],annotations):
        matches=[line for line in lines if line.startswith(t+'..')]
        assert len(matches)==1 and re.search(r'\.+\s*'+re.escape(labels[t])+r'$',matches[0]),(t,matches)
        assert pdf.get_page_number(annotation['/Dest'][0].get_object())==physical[t],t
# PDF viewer labels agree with the printed footer; visual content is untouched.
writer=PdfWriter(clone_from=render)
writer.set_page_label(0,0,prefix='Cover')
writer.set_page_label(1,4,style='/r',start=1)
writer.set_page_label(5,len(pdf.pages)-1,style='/D',start=1)
finalpdf=R/'Data_Efficient_Adaptation_Paper.pdf'
with finalpdf.open('wb') as f:writer.write(f)
check=PdfReader(finalpdf)
assert len(check.pages)==len(pdf.pages)==34
assert check.page_labels==['Cover','i','ii','iii','iv']+[str(i) for i in range(1,30)]
assert all(x.get_contents().get_data()==y.get_contents().get_data() for x,y in zip(pdf.pages,check.pages))
report={'page_count':len(pdf.pages),'contents_entries':len(targets['headings']),'table_entries':9,'verified_navigation_links':len(links),'verified_page_references':len(labels),'research_paragraphs_preserved':len(source_text),'table_cells_preserved':len(ac),'preserve_only_package_parts':len(unchanged),'sections':3,'page_labels':check.page_labels,'table_numbers':['3.1','3.2','4.1','4.2','4.3','4.4','4.5','4.6','B.1'],'field_refresh':'TOC and table-list fields contain verified cached results. Refresh fields manually after future content edits. Microsoft Word refresh was not executed.','docx_sha256':sha256(out.read_bytes()).hexdigest(),'pdf_sha256':sha256(finalpdf.read_bytes()).hexdigest()}
(R/'paper-format-verification.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
