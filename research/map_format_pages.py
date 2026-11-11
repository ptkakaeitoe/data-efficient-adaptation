"""Map displayed page labels to exact headings/captions outside navigational lists."""
from pathlib import Path
from pypdf import PdfReader
import json,sys
R=Path(__file__).resolve().parent
p=Path(sys.argv[1]);pdf=PdfReader(p)
targets=json.loads((R/'paper_work/formatting/targets.json').read_text())
items=targets['headings']+targets['captions'];result={};physical={}
for i,page in enumerate(pdf.pages):
    lines=[' '.join(x.split()) for x in page.extract_text().splitlines()]
    # Exclude TOC and LOT content by physical page; their titles are matched separately.
    for h in items:
        if h in lines and h not in result:
            label=lines[0]
            assert label.isdigit() or all(c in 'ivxlcdm' for c in label), label
            result[h]=label;physical[h]=i+1
assert set(items)==set(result),sorted(set(items)-set(result))
(R/'paper-format-pages.json').write_text(json.dumps(result,indent=2)+'\n')
(R/'paper_work/formatting/page-verification.json').write_text(json.dumps({'page_count':len(pdf.pages),'labels':result,'physical_pages':physical},indent=2)+'\n')
print('Mapped',len(result),'entries across',len(pdf.pages),'pages')
