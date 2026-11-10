from pathlib import Path
from pypdf import PdfReader
import json,sys,re
w=Path('/Users/ptk/Downloads/first_ml_model/research/paper_work')
pdf=PdfReader(next((w/sys.argv[1]).glob('*.pdf')))
heads=json.loads((w/'headings.json').read_text()); pages={}
for i,page in enumerate(pdf.pages):
 if i<5:continue
 text=' '.join(page.extract_text().split())
 for h in heads:
  if h in text and h not in pages:pages[h]=i+1
(w/'pages.json').write_text(json.dumps(pages,indent=2))
print('Pages',len(pdf.pages),'mapped',len(pages),'missing',[h for h in heads if h not in pages and h not in ['Abstract','Acknowledgements','Table of Contents','List of Tables']])
print('\n'.join(f'{i+1}: '+p.extract_text()[:90].replace('\n',' | ') for i,p in enumerate(pdf.pages)))
