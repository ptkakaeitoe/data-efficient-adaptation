"""Improve manuscript navigation without changing research text or table data.
Run after build_paper.py. Page labels are populated from the rendered PDF map.
"""
from pathlib import Path
from copy import deepcopy
from zipfile import ZipFile, ZIP_DEFLATED
from lxml import etree as E
import json, re, sys
ROOT = Path(__file__).resolve().parent
(ROOT/'paper_work/formatting').mkdir(parents=True,exist_ok=True)
SOURCE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT/'Data_Efficient_Adaptation_Paper.docx'
OUT = ROOT/'Data_Efficient_Adaptation_Paper.docx'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS={'w':W,'r':R}
def el(tag, **attrs):
    x=E.Element('{%s}%s'%(W,tag))
    for k,v in attrs.items(): x.set('{%s}%s'%(W,k),str(v))
    return x
def txt(x): return ''.join(x.xpath('.//w:t/text()',namespaces=NS))
def ppr(p):
    n=p.find('w:pPr',NS)
    if n is None:n=el('pPr');p.insert(0,n)
    return n
def setchild(parent,name,**attrs):
    for x in parent.findall('w:'+name,NS):parent.remove(x)
    x=el(name,**attrs);parent.append(x);return x
def run(text=None,bold=False,size=22):
    r=el('r');pr=el('rPr');pr.append(el('rFonts',ascii='Times New Roman',hAnsi='Times New Roman',eastAsia='Times New Roman'));pr.append(el('color',val='000000'));pr.append(el('sz',val=size));pr.append(el('szCs',val=size))
    if bold:pr.append(el('b'))
    r.append(pr)
    if text is not None:t=el('t');t.text=text;t.set('{http://www.w3.org/XML/1998/namespace}space','preserve');r.append(t)
    return r
def field_start(p,code):
    r=run();r.append(el('fldChar',fldCharType='begin'));p.append(r)
    r=run();x=el('instrText');x.text=code;x.set('{http://www.w3.org/XML/1998/namespace}space','preserve');r.append(x);p.append(r)
    r=run();r.append(el('fldChar',fldCharType='separate'));p.append(r)
def field_end(p):
    r=run();r.append(el('fldChar',fldCharType='end'));p.append(r)
with ZipFile(SOURCE) as z: parts={n:z.read(n) for n in z.namelist()}
d=E.fromstring(parts['word/document.xml']);body=d.find('w:body',NS)
paras=body.findall('w:p',NS)
# Source is the original builder output, not an already formatted result.
assert not d.xpath('//w:bookmarkStart[starts-with(@w:name,"PaperNav")]',namespaces=NS),'Use unformatted builder output as input.'
heads=[];captions=[];nav={}
for p in paras:
    t=txt(p);s=p.find('w:pPr/w:pStyle',NS);style=s.get('{%s}val'%W) if s is not None else ''
    if style in ('Heading1','Heading2'):
        heads.append((t,p,1 if style=='Heading1' else 2))
    if re.match(r'^Table (?:[0-9]+|[A-Z])\.[0-9]+ ',t) and '\n' not in t and not p.xpath('.//w:br',namespaces=NS):captions.append((t,p))
assert len(captions)==9
pages_path=ROOT/'paper-format-pages.json'
pages=json.loads(pages_path.read_text()) if pages_path.exists() else {}
for i,(t,p) in enumerate([(t,p) for t,p,l in heads]+captions,1):
    name=f'PaperNav{i:03}';nav[t]=name
    b=el('bookmarkStart',id=1000+i,name=name);p.insert(1 if p.find('w:pPr',NS) is not None else 0,b);p.append(el('bookmarkEnd',id=1000+i))
# Navigation headings do not include themselves when fields are updated in Word.
toch=next(p for t,p,l in heads if t=='Table of Contents')
setchild(ppr(toch),'pStyle',val='NavigationHeading');setchild(ppr(toch),'outlineLvl',val=9)
styles=E.fromstring(parts['word/styles.xml'])
def style(sid,name,base='Normal',size=22,bold=False,indent=0,space=20):
    found=styles.xpath('./w:style[@w:styleId="'+sid+'"]',namespaces=NS)
    if found:s=found[0];styles.remove(s)
    s=el('style',type='paragraph',styleId=sid);s.append(el('name',val=name));s.append(el('basedOn',val=base));s.append(el('next',val=sid))
    pr=el('pPr');pr.append(el('spacing',before=0,after=space,line=269,lineRule='auto'));pr.append(el('ind',left=indent,firstLine=0));pr.append(el('jc',val='left'));pr.append(el('keepNext',val=0));pr.append(el('keepLines'));pr.append(el('outlineLvl',val=9));tabs=el('tabs');tabs.append(el('tab',val='right',leader='dot',pos=9020));pr.append(tabs);s.append(pr)
    s.append(deepcopy(run(bold=bold,size=size)[0]));styles.append(s)
style('NavigationHeading','Navigation Heading','Heading1',28,True)
style('TOC1','toc 1',size=22,bold=True)
style('TOC2','toc 2',size=22,indent=360)
style('TableofFigures','table of figures',size=24,space=160)
# Standard Caption style gives all nine table captions a reliable list source.
for t,p in captions:
    pr=ppr(p);setchild(pr,'pStyle',val='Caption');setchild(pr,'keepLines');setchild(pr,'keepNext',val=0)
    setchild(pr,'spacing',before=100,after=200,line=264,lineRule='auto')
    setchild(pr,'outlineLvl',val=9)
# Each entry is a separate paragraph with a live internal link and cached PAGEREF.
def entry(t,level=1,table=False):
    p=el('p');pr=el('pPr');pr.append(el('pStyle',val='TableofFigures' if table else f'TOC{level}'));pr.append(el('ind',left=0 if table or level==1 else 360,firstLine=0));pr.append(el('jc',val='left'));pr.append(el('keepNext',val=0));pr.append(el('keepLines'));pr.append(el('spacing',before=80 if level==1 and t.startswith(('Chapter','References','Appendix')) else 0,after=160 if table else 20,line=276 if table else 269,lineRule='auto'));tabs=el('tabs');tabs.append(el('tab',val='right',leader='dot',pos=9020));pr.append(tabs);p.append(pr)
    h=el('hyperlink',anchor=nav[t],history=1);h.append(run(t,bold=level==1 and not table,size=24 if table else 22));r=run(size=24 if table else 22);r.append(el('tab'));h.append(r)
    field_start(h,' PAGEREF '+nav[t]+' \\h ')
    h.append(run(str(pages.get(t,'0')),bold=level==1 and not table,size=24 if table else 22));field_end(h);p.append(h);return p
oldtoc=toch.getnext();loth=next(p for t,p,l in heads if t=='List of Tables');oldlot=loth.getnext()
# Include front matter, then all chapters, subordinate sections, references and appendices.
toc_items=[(t,l) for t,p,l in heads if t!='Table of Contents']
newtoc=[entry(t,l) for t,l in toc_items]
# Place outer TOC field in the first and last result paragraphs without blank lines.
first=newtoc[0]; saved=list(first)[1:]
for x in saved:first.remove(x)
field_start(first,' TOC \\o "1-2" \\h \\z \\u ')
for x in saved:first.append(x)
field_end(newtoc[-1])
for p in newtoc:oldtoc.addprevious(p)
body.remove(oldtoc)
newlot=[entry(t,table=True) for t,p in captions]
first=newlot[0];saved=list(first)[1:]
for x in saved:first.remove(x)
field_start(first,' TOC \\h \\z \\t "Caption,1" ')
for x in saved:first.append(x)
field_end(newlot[-1])
for p in newlot:oldlot.addprevious(p)
body.remove(oldlot)
# Cover is unnumbered; preliminary pages use Roman numerals; Chapter 1 starts at 1.
base=deepcopy(body.find('w:sectPr',NS))
rels=E.fromstring(parts['word/_rels/document.xml.rels']);REL='http://schemas.openxmlformats.org/package/2006/relationships'
ct=E.fromstring(parts['[Content_Types].xml']);CT='http://schemas.openxmlformats.org/package/2006/content-types'
for i in [1,2,3]:
    rid=f'rIdPaperFooter{i}';x=E.SubElement(rels,'{%s}Relationship'%REL);x.set('Id',rid);x.set('Type',R+'/footer');x.set('Target',f'footerPaper{i}.xml')
    x=E.SubElement(ct,'{%s}Override'%CT);x.set('PartName',f'/word/footerPaper{i}.xml');x.set('ContentType','application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml')
    foot=el('ftr');p=el('p');pr=el('pPr');pr.append(el('jc',val='center'));pr.append(el('spacing',before=0,after=0));p.append(pr)
    if i>1:field_start(p,' PAGE ');p.append(run('1',size=22));field_end(p)
    foot.append(p);parts[f'word/footerPaper{i}.xml']=E.tostring(foot,xml_declaration=True,encoding='UTF-8',standalone=True)
def section(i,fmt=None):
    s=deepcopy(base)
    for x in list(s):
        if E.QName(x).localname in ('footerReference','headerReference','type','pgNumType','titlePg'):s.remove(x)
    ref=el('footerReference',type='default');ref.set('{%s}id'%R,f'rIdPaperFooter{i}');s.insert(0,ref)
    s.insert(1,el('type',val='nextPage'))
    if fmt:s.append(el('pgNumType',fmt=fmt,start=1))
    return s
abstract=next(p for t,p,l in heads if t=='Abstract');ppr(abstract.getprevious()).append(section(1))
setchild(ppr(abstract),'pageBreakBefore',val=0)
ppr(newlot[-1]).append(section(2,'lowerRoman'))
ch1=next(p for t,p,l in heads if t=='Chapter 1 Introduction');setchild(ppr(ch1),'pageBreakBefore',val=0)
body.replace(body.find('w:sectPr',NS),section(3,'decimal'))
# Avoid table-row splits; align numeric data deliberately while keeping data unchanged.
for table in body.findall('w:tbl',NS):
    rows=table.findall('w:tr',NS)
    for ri,row in enumerate(rows):
        trpr=row.find('w:trPr',NS)
        if trpr is None:trpr=el('trPr');row.insert(0,trpr)
        setchild(trpr,'cantSplit')
        for ci,cell in enumerate(row.findall('w:tc',NS)):
            pr=cell.find('w:tcPr',NS)
            if pr is None:pr=el('tcPr');cell.insert(0,pr)
            setchild(pr,'vAlign',val='center')
            for p in cell.findall('w:p',NS):
                if ci>0 and (ri==0 or re.match(r'^[+\-0-9]',txt(p))):setchild(ppr(p),'jc',val='center')
# Keep cached tables stable on opening. Refresh them explicitly after content edits.
settings=E.fromstring(parts['word/settings.xml']);setchild(settings,'updateFields',val='false')
for name,root in [('word/document.xml',d),('word/styles.xml',styles),('word/_rels/document.xml.rels',rels),('[Content_Types].xml',ct),('word/settings.xml',settings)]:parts[name]=E.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
with ZipFile(OUT,'w',ZIP_DEFLATED) as z:
    for n,b in parts.items():z.writestr(n,b)
(ROOT/'paper_work/formatting/targets.json').write_text(json.dumps({'headings':[t for t,l in toc_items],'captions':[t for t,p in captions]},indent=2))
print(OUT)
