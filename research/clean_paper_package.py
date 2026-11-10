from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from lxml import etree as E
import json
p=Path('/Users/ptk/Downloads/first_ml_model/research/Data_Efficient_Adaptation_Paper.docx')
with ZipFile(p) as z: parts={n:z.read(n) for n in z.namelist()}
root=E.fromstring(parts['word/document.xml']);ns='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
used={v for e in root.iter() for k,v in e.attrib.items() if k.startswith('{'+ns+'}')}
rels=E.fromstring(parts['word/_rels/document.xml.rels']);removed=[]
for rel in list(rels):
 typ=rel.get('Type','').split('/')[-1]
 if (typ in ['image','hyperlink'] and rel.get('Id') not in used) or typ=='customXml':
  if typ=='image':removed.append('word/'+rel.get('Target'))
  rels.remove(rel)
removed += [n for n in parts if n.startswith('customXml/')]
for n in removed:parts.pop(n,None)
parts['word/_rels/document.xml.rels']=E.tostring(rels,xml_declaration=True,encoding='UTF-8',standalone=True)
ct=E.fromstring(parts['[Content_Types].xml'])
for x in list(ct):
 if x.get('PartName','').lstrip('/') in removed:ct.remove(x)
parts['[Content_Types].xml']=E.tostring(ct,xml_declaration=True,encoding='UTF-8',standalone=True)
with ZipFile(p,'w',ZIP_DEFLATED) as z:
 for n,d in parts.items():z.writestr(n,d)
w=p.parent/'paper_work';(w/'removed_template_content.json').write_text(json.dumps(removed,indent=2))
with (w/'artifact.md').open('a') as f:f.write('\nFinal content cleanup intentionally removes unused source-study illustrations, hyperlinks, and bibliography custom XML after replacing the corresponding body slots. The retained cover logo, styles, numbering, theme, font table, notes, geometry, and settings are unchanged. The content-type and document-relationship parts change only for these removed source-content references.\n')
print('Removed unrelated source assets',len(removed),'final bytes',p.stat().st_size)
