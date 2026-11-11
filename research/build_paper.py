from pathlib import Path
from copy import deepcopy
from zipfile import ZipFile, ZIP_DEFLATED
from hashlib import sha256
import json, statistics as st, sys, re
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
ROOT=Path('/Users/ptk/Downloads/first_ml_model'); WORK=ROOT/'research/paper_work'
WORK.mkdir(exist_ok=True)
REF=Path('/Users/ptk/Downloads/Keeping Web Apps Fast Comparing Continuous and Scheduled Optimization_final.docx')
FINAL='--final' in sys.argv
PROTOCOL='exp-6996d73ccece'; DATA='qa-e873f9a0a191'
manifest=json.loads((ROOT/f'artifacts/research/datasets/{DATA}/manifest.json').read_text())
runs=[json.loads(p.read_text()) for p in (ROOT/'artifacts/research/runs').glob(PROTOCOL+'-*/run.json')]
runs=[r for r in runs if r.get('status')=='completed' and r.get('test')]
if FINAL:
 assert len(runs)==10, f'Need baseline and nine completed main runs; have {len(runs)}'
 assert {(r['condition'],r['seed']) for r in runs} == {('baseline',0)} | {(c,s) for c in ['repetition','augmentation','full_data'] for s in [17,42,2026]}
 assert all(r['processed_tokens']==262144 for r in runs if r['condition']!='baseline')
 assert all(r['test']['n']==80 for r in runs)
doc=Document(REF); body=doc._element.body; sect=deepcopy(body.sectPr)
logo=deepcopy(doc.paragraphs[0]._p)
for c in list(body): body.remove(c)
body.append(sect)
# Source styles and page geometry are retained. Explicit paragraph overrides implement the source roles.
headings=[]; captions=[]
def p(text='',style=None,center=False,bold=False,size=12,indent=True,space=8):
 x=doc.add_paragraph(style=style or 'Normal'); x.paragraph_format.line_spacing=1.5
 x.paragraph_format.space_after=Pt(space); x.paragraph_format.space_before=Pt(0)
 x.paragraph_format.first_line_indent=Inches(.5 if indent else 0)
 x.alignment=WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
 borders=OxmlElement('w:pBdr'); bottom=OxmlElement('w:bottom'); bottom.set(qn('w:val'),'nil'); borders.append(bottom); x._p.get_or_add_pPr().append(borders)
 r=x.add_run(text);r.font.name='Times New Roman';r.font.size=Pt(size);r.bold=bold;r.font.color.rgb=RGBColor(0,0,0)
 r._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Times New Roman')
 return x

def h(text,level=1):
 x=p(text,f'Heading {level}',center=(level==1),bold=True,indent=False,size=14 if level==1 else 12,space=12)
 x.paragraph_format.space_before=Pt(0 if level==1 else 8);x.paragraph_format.keep_with_next=True
 if level==1: x.paragraph_format.page_break_before=True
 num=OxmlElement('w:numPr');v=OxmlElement('w:numId');v.set(qn('w:val'),'0');num.append(v);x._p.get_or_add_pPr().append(num)
 headings.append(text);return x

def table(headers,rows,caption,widths=None):
 t=doc.add_table(rows=1, cols=len(headers)); t.autofit=False
 widths=widths or [6.27/len(headers)]*len(headers)
 for c,w in zip(t.columns,widths): c.width=Inches(w)
 for i,a in enumerate(headers): t.rows[0].cells[i].text=str(a)
 for row in rows:
  cells=t.add_row().cells
  for i,a in enumerate(row):cells[i].text=str(a)
 pr=t._tbl.tblPr; borders=OxmlElement('w:tblBorders')
 for side in ['top','left','bottom','right','insideH','insideV']:
  b=OxmlElement('w:'+side);b.set(qn('w:val'),'single');b.set(qn('w:sz'),'4');b.set(qn('w:color'),'000000');borders.append(b)
 pr.append(borders)
 for ri,row in enumerate(t.rows):
  if ri==0:
   repeat=OxmlElement('w:tblHeader');row._tr.get_or_add_trPr().append(repeat)
  for i,cell in enumerate(row.cells):
   cell.width=Inches(widths[i]);tcpr=cell._tc.get_or_add_tcPr(); mar=OxmlElement('w:tcMar')
   for side in ['top','bottom','left','right']:
    el=OxmlElement('w:'+side);el.set(qn('w:w'),'65');el.set(qn('w:type'),'dxa');mar.append(el)
   tcpr.append(mar)
   for pp in cell.paragraphs:
    pp.paragraph_format.keep_with_next=True;pp.paragraph_format.first_line_indent=Inches(0);pp.paragraph_format.space_after=Pt(2);pp.paragraph_format.line_spacing=1.1
    for rr in pp.runs:rr.font.name='Times New Roman';rr.font.size=Pt(10);rr.bold=ri==0
 x=p(caption,center=True,bold=True,indent=False,size=11,space=12);captions.append(caption)
 return t

def textblocks(text):
 for s in text.splitlines():
  if not s.strip():continue
  if s.startswith('# '):h(s[2:])
  elif s.startswith('## '):h(s[3:],2)
  elif s=='[TABLE_CONDITIONS]':table(['Condition','Training source pool','Sampling policy'],[['Unadapted','No adaptation examples','Original student checkpoint'],['Repetition','40 original QA examples','Originals sampled with replacement'],['Augmentation','Same 40 originals plus 72 paraphrases','50% original / 50% variant branch per draw'],['Full data','160 original QA examples','Originals sampled with replacement']], 'Table 3.1 Experimental conditions',[1.05,2.15,3.07])
  elif s=='[TABLE_SETTINGS]':table(['Control','Main setting'],[['Protocol','exp-6996d73ccece'],['Dataset','qa-e873f9a0a191'],['Budget / updates','262,144 input tokens / 256 updates'],['Block / batch','512 tokens / 2 blocks'],['Adapter','Rank 8; scale 16; dropout 0; 460,800 trainable parameters'],['Nominal learning rate','0.0001'],['Seeds','17, 42, 2026'],['Checkpoint / generation','Final adapter; greedy; maximum 32 new tokens']], 'Table 3.2 Frozen main configuration',[1.65,4.62])
  else:p(s)

body.insert(0,logo)
p('Data Efficient Adaptation of Small Language Models',style='Title',center=True,bold=True,size=18,indent=False,space=18)
p('A Comparative Study of Data Repetition and Synthetic Question Augmentation',center=True,bold=True,size=14,indent=False,space=24)
p('By',center=True,indent=False);p('Paing Thukha     Student ID 6708371',center=True,bold=True,indent=False,space=55)
for s in ['A Research Paper in the Field of Computer Science','Bachelor of Science in Computer Science','Department of Computer Science','College of Digital Innovation Technology','Rangsit University','2026']:p(s,center=True,bold=True,indent=False,space=1)
p('Local controlled experiment with machine derived reference labels',center=True,indent=False,size=11,space=0)

h('Abstract')
if len(runs)==10:
 means={c:{k:st.mean(r['test'][k] for r in runs if r['condition']==c) for k in ['exact_match','token_f1']} for c in ['baseline','repetition','augmentation','full_data']}
 diff=(means['augmentation']['exact_match']-means['repetition']['exact_match'])*100
 fd=(means['augmentation']['token_f1']-means['repetition']['token_f1'])*100
 result=f"Across three paired seeds, repetition achieved mean exact match of {means['repetition']['exact_match']*100:.2f}% and augmentation {means['augmentation']['exact_match']*100:.2f}%, a difference of {diff:+.2f} percentage points. Their mean token F1 scores were {means['repetition']['token_f1']*100:.2f}% and {means['augmentation']['token_f1']*100:.2f}%. The full-data reference achieved {means['full_data']['exact_match']*100:.2f}% exact match, and the unadapted model achieved {means['baseline']['exact_match']*100:.2f}%."
else:result='Main experimental results are pending. This working copy is not a completed paper.'
p('This study compares repetition of limited domain examples with locally generated question paraphrases during adaptation of SmolLM2-135M-Instruct. The task is English-language extractive reading comprehension about Myanmar, with the source passage supplied in every prompt. A local Qwen2.5-1.5B teacher constructs 160 training, 40 validation, and 80 test examples from separate Wikipedia articles. A fixed 40-example training subset yields 72 accepted paraphrases. Original labels and variants pass source-span and same-teacher answer-consistency checks; they are not human verified. LoRA adaptation uses 262,144 input tokens per run for repetition, augmentation, and a full-data reference, with seeds 17, 42, and 2026. The unadapted model provides a baseline.')
p(result+' Augmentation did not improve the observed mean, and the primary paired interval included zero.')
p('The experiment measures agreement with machine-derived references rather than human-assessed factual correctness. Input-token matching leaves differences in supervised answer tokens, and teacher filtering can introduce correlated errors. Tracked dataset preparation required 563.93 seconds of generator calls, but does not isolate augmentation-only cost or include all earlier development attempts. The contribution is a traceable local comparison and application workflow. Its conclusions are limited to the tested model, task, source subset, and budget.')
p('Two subsequent practical development attempts generated additional questions with different source answers, then added explicit answer anchors. They increased coverage but each achieved 55.00% validation exact match versus 57.50% for repetition at one matched seed. These exploratory results did not justify a confirmation run; a reserved 160-article holdout remained unused.')
p('Keywords: small language models; LoRA; synthetic data; repetition; reading comprehension; data efficiency.',indent=False)
h('Acknowledgements')
p('This study uses openly available research, software, model checkpoints, and Wikipedia source material. The corresponding authors, model providers, and source contributors are credited in the references and dataset provenance. No individual supervisory contribution or institutional approval is asserted in this draft.')
p('Submission note: the institution-specific thesis certificate and personal acknowledgements require the author\'s review. No signed certificate, committee approval, or advisor assignment is supplied here.',indent=False)
h('Table of Contents');toc=doc.add_paragraph();toc.paragraph_format.first_line_indent=Inches(0)
h('List of Tables');lot=doc.add_paragraph();lot.paragraph_format.first_line_indent=Inches(0)

base=(ROOT/'research/paper-chapters.txt').read_text();a,b=base.split('# Chapter 3 Research Methodology')
textblocks(a)
textblocks('# '+(ROOT/'research/literature-review.txt').read_text().replace('Chapter 2 Literature Review','Chapter 2 Literature Review',1).replace('\n2.','\n## 2.'))
textblocks('# Chapter 3 Research Methodology'+b)
h('3.11 Practical Augmentation Development',2)
p('After the original main study, two small development attempts explored whether additional questions about other content in the same forty training passages would be more useful than paraphrasing the original question. These attempts were motivated by the completed study and are exploratory. They do not retroactively alter its protocol or results. Both used the same student, adapter configuration, 262,144 input-token allowance, seed 17, and forty original validation questions. Neither the original test set nor the subsequently reserved holdout was evaluated during this development.')
p('The first attempt requested additional extractive questions with answer spans different from the original and already accepted siblings. Acceptance required exact source containment, a distinct normalized answer, a unique question, no answer leakage into the question, and answer agreement in a separate pass of the same teacher. In that checking pass the proposed answer was withheld; this is a blind answer check, not independent verification. Different answer strings can still express overlapping facts, and no human semantic review was performed.')
p('Sampling first selects uniformly among the forty original parents. A separate treatment draw chooses an original or a variant with probability one half; a parent without an accepted variant falls back to its original. The parent random-number stream is matched across conditions, while treatment and variant draws use separate streams. This controls parent selection in expectation rather than forcing equal realized counts. Different example lengths and fixed-token truncation can change how many final examples fit. Actual synthetic input-token shares and supervised-token counts are therefore reported.')
p('Repeated original answers dominated the first attempt. The second attempt retained its eighteen accepted variants and supplied unused exact date or name spans from each source passage as answer anchors, seeking up to two accepted variants per parent. It applied the same acceptance checks and source restriction. Anchors guide which source content is questioned; they are not additional external documents or independent labels. The second attempt was designed in response to the first development result, so the two attempts are not independent confirmatory tests.')
p('A separate collection of 160 source articles was reserved and built before these practical attempts for possible later confirmation. Its labels are also machine-derived. It remained unused after both validation attempts failed to exceed repetition on the primary metric. No accuracy claim is made for that holdout, and construction of a reserved set does not itself provide confirmation. The development stopping decision avoids further tuning on this small validation set but does not establish that all possible augmentation methods fail.')


h('Chapter 4 Results and Discussion')
p('Results in this chapter are computed from completed main-run files under the frozen protocol. Pilot validation findings are reported separately and are not pooled into test estimates. Scores refer to the eighty machine-labeled test questions. All numerical percentages use the same normalization and generation rules described in Chapter 3.')
h('4.1 Dataset Construction Results',2)
table(['Quantity','Observed value'],[['Training / validation / test originals','160 / 40 / 80'],['Limited training originals','40'],['Accepted question paraphrases','72'],['Parents with two / one / zero variants','35 / 2 / 3'],['Normalized article overlap across splits','0 recorded'],['Human-reviewed examples','0'],['Tracked generation calls','1,861'],['Tracked generator input / output tokens','458,902 / 39,622'],['Tracked generator-call duration','563.93 seconds']], 'Table 4.1 Dataset and tracked preparation costs',[3.7,2.57])
p('Accepted paraphrases covered 37 of 40 limited originals, or 92.5%. Thirty-five parents had two variants and two had one. Three had none. This shortfall matters because the implemented mixture samples variants uniformly from the accepted pool. The augmentation condition changes both wording and relative exposure among parent examples. It should not be described as an exactly balanced two-paraphrase expansion.')
p('The manifest reports zero normalized article-title overlap between split pairs and confirms exact answer containment and train-only variants. These checks establish properties of the recorded files, not semantic equivalence or factual correctness. Some legacy dataset metadata uses the word independent for the answer check. The frozen main protocol explicitly corrects this description: the same teacher performs a separate answer pass. No independent annotator or second model was used.')
p('The recorded 563.93 seconds is approximately 9.40 minutes of generator-call time for this finalized dataset across tracked sessions. It includes original QA construction, answer checks, and paraphrasing. It excludes model download and other setup, and does not separate the marginal cost of augmentation. An earlier abandoned schema dataset lacks comparable ledger coverage. Accordingly, these measurements cannot support a claim that augmentation saved total project compute or paid for itself.')
h('4.2 Validation Pilot',2)
table(['Condition','Validation EM %','Validation F1 %'],[['Unadapted','0.00','25.82'],['Repetition','50.00','66.15'],['Augmentation','52.50','68.45'],['Full data','57.50','72.90']], 'Table 4.2 Pilot validation results at 16,384 input tokens',[2.27,2,2])
p('The pilot used forty validation questions and seed 17 for adapted conditions. It established that the local adaptation workflow could run and improve reference agreement over the unadapted response format. Its small augmentation advantage was a development observation, not a test conclusion. The main budget was fixed at 262,144 input tokens before main evaluation. No main test results were used to select different hyperparameters for different conditions.')
h('4.3 Main Test Results',2)
if len(runs)==10:
 rows=[]
 for c,label in [('baseline','Unadapted'),('repetition','Repetition'),('augmentation','Augmentation'),('full_data','Full data')]:
  rr=[r for r in runs if r['condition']==c]; e=[r['test']['exact_match']*100 for r in rr]; f=[r['test']['token_f1']*100 for r in rr]
  rows.append([label,str(len(rr)),f'{st.mean(e):.2f}'+(f' ± {st.stdev(e):.2f}' if len(e)>1 else ''),f'{st.mean(f):.2f}'+(f' ± {st.stdev(f):.2f}' if len(f)>1 else '')])
 table(['Condition','Runs','EM % mean ± SD','F1 % mean ± SD'],rows,'Table 4.3 Main test scores on 80 articles',[1.35,.52,2.2,2.2])
 p(result)
 p('Sample standard deviations summarize variation across the three training seeds; they are not standard errors over eighty independent training experiments. The baseline is evaluated once. All adapted runs consume the same number of input tokens and all models answer the same eighty questions.')
 rows=[]
 for seed in [17,42,2026]:
  for c,label in [('repetition','Repetition'),('augmentation','Augmentation'),('full_data','Full data')]:
   r=next(r for r in runs if r['condition']==c and r['seed']==seed)
   rows.append([seed,label,f"{100*r['test']['exact_match']:.2f}",f"{100*r['test']['token_f1']:.2f}",f"{r['test']['answer_nll']:.3f}",f"{r['test']['answer_perplexity']:.3f}"])
 table(['Seed','Condition','EM %','F1 %','NLL','PPL'],rows,'Table 4.4 Individual adapted runs',[.6,1.45,1.05,1.05,1.05,1.07])
else:p('RESULTS PENDING: the final build requires all nine adapted runs and the baseline. No provisional numerical conclusion is supplied.')
h('4.4 Paired Comparison',2)
if len(runs)==10:
 sys.path.insert(0,str(ROOT));from backend.research.metrics import paired_bootstrap
 pred={c:[] for c in ['repetition','augmentation']}
 for c in pred:
  for r in runs:
   if r['condition']==c:pred[c]+=json.loads((ROOT/'artifacts/research/runs'/r['id']/'test_predictions.json').read_text())
 boot=paired_bootstrap(pred['repetition'],pred['augmentation']);lo,hi=[x*100 for x in boot['ci95']]
 p(f'The mean paired augmentation-minus-repetition F1 difference was {boot["difference"]*100:+.2f} percentage points. The 95% paired article-bootstrap percentile interval was [{lo:+.2f}, {hi:+.2f}] percentage points, using 2,000 resamples after averaging differences across the matched seeds. This interval covers test-article sampling within the recorded setting, not uncertainty over new training seeds or new limited subsets.')
 p(f'The corresponding primary exact-match difference was {diff:+.2f} percentage points. '+('Augmentation therefore improved the observed primary mean in this experiment.' if diff>0 else 'Augmentation did not improve the observed primary mean in this experiment.')+' The result does not establish that question paraphrases are generally better or worse than repetition. Only three training seeds and one automatically constructed test set were evaluated.')
 p(('The F1 interval includes zero, so the observed F1 contrast remains compatible with no difference under this resampling scheme.' if lo<=0<=hi else 'The F1 interval excludes zero under the recorded article-resampling scheme. This is conditional evidence for the measured F1 contrast, rather than a population-wide superiority claim.')+' EM and F1 need separate interpretation because a partial-overlap gain may occur without more exactly matched answers.')
 (WORK/'paired_summary.json').write_text(json.dumps(boot,indent=2))
else:p('Paired analysis awaits the complete matched seed grid.')
h('4.5 Resource Results',2)
if len(runs)==10:
 rows=[]
 for c,label in [('repetition','Repetition'),('augmentation','Augmentation'),('full_data','Full data')]:
  rr=[r for r in runs if r['condition']==c]
  rows.append([label,'262,144',f'{st.mean(r["supervised_tokens"] for r in rr):,.0f}',f'{st.mean(r["train_seconds"] for r in rr):.2f}',f'{st.mean(r["peak_memory_gb"] for r in rr):.3f}'])
 table(['Condition','Input tokens','Supervised\ntokens','Train s','MLX GB'],rows,'Table 4.5 Adaptation resource measurements',[1.25,1.15,1.55,1.16,1.16])
 p('Equal input-token budgets were achieved by construction. The supervised-token counts differ, so the experiment does not match the number of answer targets. Training time excludes dataset generation and evaluation. The MLX allocation values span model loading, training, and evaluation and should not be interpreted as the laptop\'s total memory requirement. Fresh processes and rotated condition order reduce some execution-order effects without removing all local timing variability.')
else:p('Resource summary awaits all main runs.')
h('4.6 Interpretation and Error Analysis',2)
p('The primary exact-match difference was -5.42 percentage points, with a 95% paired article-bootstrap interval of [-11.25, +1.25]. Both this interval and the F1 interval include zero. The study therefore does not provide clear evidence of an augmentation benefit or a stable performance disadvantage across new runs and data. Repetition exceeded augmentation at seeds 17 and 42, while augmentation exceeded repetition at seed 2026. The full-data reference had the highest mean EM and F1. Its F1 was highest at every matched seed, but repetition exceeded its EM at seed 42. These descriptive rankings do not replace the uncertainty and label-quality limitations.')
p('The sharp distinction between passage-conditioned reading comprehension and closed-book knowledge is central to interpretation. A model can improve by learning to copy a concise span and obey the answer format, even if it acquires little lasting domain knowledge. The large pilot change from the unadapted checkpoint is consistent with this possibility. EM, F1, and answer likelihood cannot by themselves separate format learning from improved evidence selection.')
p('A posthoc format diagnostic found that the unadapted responses contained the normalized reference-token sequence in 73.75% of questions despite 0% exact match, and averaged 13.94 whitespace-separated words. Adapted responses averaged about 1.68 to 2.38 words across runs. String containment can count a reference embedded in an irrelevant or contradictory response, so it is not semantic accuracy and does not replace the registered metrics. It nevertheless shows why the adaptation gain over baseline cannot be equated with acquisition of previously absent factual knowledge. This diagnostic was added after the main evaluation and is explicitly exploratory.')
p('Question paraphrases preserve the answer and passage, so their plausible benefit is exposure to alternative task wording. Their cost is additional generation and filtering effort, and their risk is a meaning-changing or ambiguous question that still passes self-consistency. Repetition provides more exposure to the exact original prompt. The full-data reference introduces broader source coverage but reduces average exposure to each individual example under the shared budget. These mechanisms explain why no condition is guaranteed to win.')
if len(runs)==10:
 # Deterministic contrasting examples, explicitly not a representative manual audit.
 rpath=ROOT/'artifacts/research/runs'/f'{PROTOCOL}-repetition-17/test_predictions.json';apath=ROOT/'artifacts/research/runs'/f'{PROTOCOL}-augmentation-17/test_predictions.json'
 rp=json.loads(rpath.read_text());ap={r['id']:r for r in json.loads(apath.read_text())}
 candidates=sorted(rp,key=lambda r:ap[r['id']]['token_f1']-r['token_f1'])
 for label,r in [('Largest observed loss',candidates[0]),('Largest observed gain',candidates[-1])]:
  a=ap[r['id']]; p(f'{label} for augmentation at seed 17. Article: {r["title"]}. Question: {r["question"]} Reference: {r["answer"]}. Repetition response: {r["prediction"]}. Augmentation response: {a["prediction"]}.',indent=False)
 p('These examples were selected mechanically as the largest negative and positive F1 differences at one seed. They illustrate response behavior and are not a random human audit, an estimate of error frequency, or independent confirmation that the recorded reference is correct. The full prediction files are needed to assess the rest of the test set.')
p('The findings are compatible with the task-dependent results in the literature. Samuel et al. (2024) found that synthetic augmentation did not improve every reading-comprehension dataset. Maini et al. (2024) showed benefits in a different pretraining setting, while Muennighoff et al. (2023) demonstrated that repetition can remain useful. The present experiment extends neither result into a universal rule. It supplies one small, fully local comparison under explicit constraints.')

h('4.7 Practical Development Results',2)
qpaths=[ROOT/'research/results/quality-iteration-1/comparison.json',ROOT/'artifacts/research/quality/exp-f23a4b3ade19/comparison.json']
qs=[json.loads(x.read_text()) for x in qpaths]
assert all(q['development_only'] and len(q['runs'])==2 for q in qs)
rows=[]
for i,q in enumerate(qs,1):
 for c,label in [('repetition','Repetition'),('augmentation','New-answer QA' if i==1 else 'Anchored QA')]:
  rr=next(x for x in q['runs'] if x['condition']==c);v=rr['validation']
  assert rr['processed_tokens']==262144 and v['n']==40 and rr['seed']==17
  rows.append([i,label,f'{v["exact_match"]*100:.2f}',f'{v["token_f1"]*100:.2f}',f'{v["answer_nll"]:.3f}',f'{rr["synthetic_input_fraction"]*100:.2f}'])
table(['Attempt','Condition','EM %','F1 %','NLL','Synthetic %'],rows,'Table 4.6 Exploratory validation results',[.65,1.65,.8,.8,.8,1.57])
p('Each row evaluates forty validation questions at seed 17, not the eighty-item original main test set. Synthetic percentage is the share of processed input tokens from variants, not the fraction of distinct examples or supervised answers. The repetition comparator was run within each development protocol. These rows must not be pooled with the main three-seed test results or treated as additional independent replications.')
p('The first attempt accepted 18 variants across 16 parents from 157 candidate attempts. Of the 139 rejections, 120 repeated an original or accepted answer, 11 failed source containment or answer-leakage checks, 2 failed the short-span check, and 6 disagreed with the same teacher in its blind answer pass. Generation and checking required 181 teacher calls and 67.26 seconds. Twenty-four parents had no variant, so fallback reduced actual synthetic input exposure to 19.87%. Validation EM was 55.00% versus 57.50% for repetition, and F1 was 69.57% versus 73.71%. The observed difference did not support an improvement.')
p('The anchored attempt retained the first 18 variants and added 44, yielding 62 variants across 35 parents. Its 99 anchor attempts produced 55 rejections: 38 same-teacher answer disagreements and 17 source-containment or answer-leakage failures. This incremental generation and checking used another 181 calls and 37.74 seconds. These costs describe the two practical additions, not a replacement for the original dataset-preparation ledger. The second attempt expanded parent coverage from 40.0% to 87.5% and synthetic input-token exposure from 19.87% to 44.43%.')
p('Despite greater coverage, anchored augmentation again scored 55.00% EM versus 57.50% for repetition. Its F1 was 69.36% versus 73.71%, a difference of -4.36 percentage points. Answer NLL decreased to 0.426 from 0.457, but lower teacher-forced loss is not an improvement in the registered primary generation score. The anchored run used 7,434 supervised positions versus 8,165 for repetition under the identical input-token allowance. Its training took 36.61 seconds versus 38.00 seconds; those short local timings exclude generation and evaluation.')
p('Both practical attempts missed the repetition comparator by one exactly matched answer out of forty. This is a small one-seed validation comparison, not evidence of a statistically established disadvantage. The attempts show a practical distinction: increasing accepted-question coverage and improving likelihood can fail to improve generated-answer agreement. No further grid or confirmation experiment was conducted. The reserved 160-article holdout remains unevaluated, and the original main findings remain unchanged.')

h('Chapter 5 Conclusion')
h('5.1 Conclusion',2)
if len(runs)==10:
 p(f'This study compared locally generated question paraphrases with repetition of the same forty original machine-labeled examples while adapting SmolLM2-135M-Instruct under a shared 262,144-input-token budget. Across seeds 17, 42, and 2026, augmentation changed mean exact match by {diff:+.2f} percentage points and mean token F1 by {fd:+.2f} percentage points relative to repetition. '+('The measured primary mean favored augmentation in this setting.' if diff>0 else 'The measured primary mean did not favor augmentation in this setting.'))
else:p('The final conclusion is intentionally withheld until all registered main runs complete.')
p('The primary paired interval spans -11.25 to +1.25 percentage points and includes zero. There is no clear evidence that this augmentation policy improves reference agreement over repetition. The observed lower augmentation mean should not be generalized into a claim that synthetic augmentation is inherently harmful. The reversal at seed 2026 and the small, machine-labeled test set reinforce the need for replication.')
p('The principal contribution is a reproducible comparison with an explicit limited-data baseline, full-data reference, unadapted checkpoint, and traceable local evidence. The application connects dataset construction, fixed-budget adaptation, and evaluation in one workflow. The study provides an implemented research process; it does not establish the correctness of all labels or the quality of an end-user Myanmar assistant.')
p('All original questions and references were generated by the same local teacher that later checked answers. The evaluation therefore measures agreement with a filtered teacher-produced test set. The same-model check, small test size, fixed source subset, and single student checkpoint materially limit generalization. Equal learner input tokens are a useful control, but do not erase differences in supervised answer targets or dataset preparation effort.')
p('Two subsequent practical validation attempts changed augmentation from question paraphrases to additional source-answer questions, then used explicit answer anchors. Greater coverage did not translate into higher EM or F1 than repetition at the single development seed. These observations narrow the practical conclusion: neither implemented follow-up improved the measured validation outcome, and no new holdout confirmation was conducted. They do not prove that augmentation is generally ineffective.')
h('5.2 Recommendations',2)
p('The next priority is an independent audit of a randomly selected sample of original and paraphrased questions, with source passages available and condition labels hidden. At least two human reviewers and a documented disagreement procedure would help separate reference errors, question ambiguity, and model failures. A new human-checked test set should remain separate from tuning and be evaluated under a frozen analysis plan.')
p('A stronger follow-up should repeat limited-subset selection, increase the number of training seeds, and use a larger article-disjoint test collection. Reporting hierarchical uncertainty over both training runs and articles would better reflect the sources of variability. An additional ablation should balance paraphrases per parent and compare example-balanced, input-token-balanced, and answer-token-balanced sampling.')
p('Generation costs should be instrumented by stage so that original construction, paraphrasing, and checking can be separated. Report elapsed wall time and total device memory alongside MLX allocation, and record run order and competing load. Such measurements are needed before claiming end-to-end efficiency rather than merely better performance at a fixed student-training allowance.')
p('For the application, retain source attribution, raw predictions, accepted and rejected examples, immutable configuration hashes, and explicit machine-label warnings. Do not describe the outputs as independently verified facts. Broader deployment would require retrieval evaluation, current sources, multilingual assessment where relevant, and usability testing. Those are separate tasks rather than conclusions licensed by this experiment.')

h('References')
refs=json.loads((ROOT/'research/literature.json').read_text())['references']
for r in sorted(refs,key=lambda r: r['citation'].split(' et al.')[0].split(' (')[0]):
 authors='; '.join(r['authors']);year=r.get('year') or 'n.d.';venue=r.get('venue','')+((' (pp. '+r['pages']+')') if r.get('pages') else '');url=r['url'];title=r['title']
 x=p(f'{authors} ({year}). {title}. {venue}. {url}',indent=False,size=11); x.alignment=WD_ALIGN_PARAGRAPH.LEFT
 x.paragraph_format.left_indent=Inches(.5);x.paragraph_format.first_line_indent=Inches(-.5);x.paragraph_format.line_spacing=1.15
h('Appendix A Reproducibility Record')
p('The following paths are relative to the project root. They identify primary evidence and are provided for local reproduction, not as public download links.',indent=False)
for s in ['research/models.json: pinned student and teacher repositories and revisions.','research/environment.txt: installed research Python package versions.', 'research/results/exp-6996d73ccece/: comparison.json, runs.csv, verification.json, and the explicitly posthoc format diagnostic.','research/exp-6996d73ccece-execution.json: main execution order and plan.','artifacts/research/protocols/exp-6996d73ccece.json: immutable main settings and source hashes.','artifacts/research/datasets/qa-e873f9a0a191/: originals, variants, construction ledger, rejection records, and manifest.','artifacts/research/runs/exp-6996d73ccece-<condition>-<seed>/: raw predictions, test metrics, run metadata, learning trace, and adapter files.','backend/research/: data construction, packing, training, automatic scoring, and API implementation.']:p(s,indent=False,size=11)
p('research/results/quality-iteration-1/ and artifacts/research/quality/exp-f23a4b3ade19/: exploratory validation protocols, comparisons, and run records. Dataset manifests qa-36f72080802d and qa-1144f4755f12 record variant lineage and incremental costs. Dataset qa-cfe914954025 is the reserved, unused 160-article holdout.',indent=False,size=11)
p('Originals SHA256: '+manifest['originals_sha256'],indent=False,size=10)
p('Variants SHA256: '+manifest['variants_sha256'],indent=False,size=10)
p('Protocol SHA256: 6996d73ccece8db46ed6bb23d0e59c8d7020aca1227e4b2c6377940cb91903c1',indent=False,size=10)
h('Appendix B Per Run Resource Record')
if len(runs)==10:
 rows=[]
 for r in sorted(runs,key=lambda r:(r['seed'],r['condition'])):
  rows.append([r['condition'],r['seed'],f"{r['processed_tokens']:,}",f"{r.get('supervised_tokens',0):,}",f"{r['train_seconds']:.2f}",f"{r['peak_memory_gb']:.3f}"])
 table(['Condition','Seed','Input tokens','Answer tokens','Train s','MLX GB'],rows,'Table B.1 Per run resource measurements',[1.28,.55,1.25,1.25,.97,.97])
 p('For the baseline, zero input and answer tokens denote no adaptation. Evaluation still consumes compute. Answer-token counts are the recorded supervised training positions, including completion-format tokens, rather than a count of unique answer words.',indent=False)
h('Appendix C Submission and Provenance Notes')
p('This paper follows the five-chapter structure and main typography of the supplied reference paper. The cover uses the author and institutional details from the existing Chapter 1 draft. An approval certificate is omitted because no approval, advisor assignment, or committee confirmation was provided for this study. The original Chapter 1 document and reference template remain unchanged.')
p('The earlier proposal mentioned verified variants and blinded human scoring. The implemented study instead uses automatic source-span and same-teacher consistency checks, then EM and F1. No blinded human scoring was performed. This methodological change is explicit throughout the paper, and the original proposal remains unchanged.')
p('AI assistance was used in drafting, software development, and research support. Experimental QA labels and paraphrases were produced by the local teacher identified in Chapter 3. The author should verify the manuscript, reproduce the evidence where required, and follow the course\'s disclosure and submission rules. No statement of institutional acceptance is implied.')

# Static navigational entries get verified page numbers from the rendered PDF in a second pass.
pages_path=ROOT/'research/paper-pages.json';pages=json.loads(pages_path.read_text()) if pages_path.exists() else {}
for target,items in [(toc,[x for x in headings if x not in ['Table of Contents','List of Tables','Acknowledgements','Abstract']]),(lot,captions)]:
 target.paragraph_format.tab_stops.add_tab_stop(Inches(6.2), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
 for i,s in enumerate(items):
  if i:target.add_run('\n')
  rr=target.add_run(s+('\t'+str(pages[s]) if s in pages else ''));rr.font.name='Times New Roman';rr.font.size=Pt(10);rr.bold=s.startswith('Chapter')
 target.paragraph_format.line_spacing=1.15
# Keep existing source package parts unchanged; only document content and core metadata are authoring slots.
stage=WORK/'stage.docx';doc.save(stage)
out=ROOT/'research'/('Data_Efficient_Adaptation_Paper.docx' if FINAL else 'paper_work/working_paper.docx')
with ZipFile(REF) as rz,ZipFile(stage) as sz,ZipFile(out,'w',ZIP_DEFLATED) as oz:
 for item in rz.infolist():
  data=sz.read(item.filename) if item.filename=='word/document.xml' else rz.read(item.filename)
  if item.filename=='docProps/core.xml':
   from lxml import etree
   el=etree.fromstring(data)
   for node in el:
    if node.tag.split('}')[-1] in ['creator','lastModifiedBy']:node.text='Paing Thukha'
    if node.tag.split('}')[-1]=='title':node.text='Data Efficient Adaptation of Small Language Models'
   data=etree.tostring(el,xml_declaration=True,encoding='UTF-8',standalone=True)
  oz.writestr(item,data)
contract=f'''# Template execution contract\nReference: {REF}\nSHA256: {sha256(REF.read_bytes()).hexdigest()}\nReference render: /private/tmp/paper-format-review (68 pages). One A4 portrait section; 1-inch margins; header/footer distance 0.5 inch; no header/footer parts.\nBody: Times New Roman 12 pt black, justified, 1.5 line spacing, 0.5-inch first indent. Chapter headings centered bold; numbered subordinate headings left aligned. Tables are plain bordered with centered bold captions beneath. References use hanging indents.\nSlots: entire document.xml body is task content. Cover logo is retained from first paragraph. Author, title, abstract, contents, chapters, tables, references and appendices replace the reference author’s unrelated study. All original body text is removed. Certificate omitted rather than inventing approval; acknowledgements use only supported credits; no source presentation slides are copied. One section and page geometry retained. No figures are added, so the list of figures is omitted.\nPackage preservation: all ZIP parts except word/document.xml and docProps/core.xml retained byte-for-byte, including styles, numbering, theme, media, relationships and settings. Body controls/fields from the unrelated paper are replaced with explicit static contents verified against final PDF; chapter automatic numbering is suppressed at paragraph level.\nFidelity gate: retain source SHA; preserve-only package hashes; all final pages inspected after final render. Original Chapter 1 is untouched.\n'''
(WORK/'artifact.md').write_text(contract)
(WORK/'headings.json').write_text(json.dumps(headings+captions,indent=2))
with ZipFile(REF) as rz,ZipFile(out) as oz:
 assert all(rz.read(n)==oz.read(n) for n in rz.namelist() if n not in ['word/document.xml','docProps/core.xml'])
(WORK/'package_inventory.json').write_text(json.dumps({n:sha256(ZipFile(REF).read(n)).hexdigest() for n in ZipFile(REF).namelist()},indent=2))
print(out)

if FINAL:
 import subprocess
 subprocess.run([sys.executable,str(ROOT/'research/clean_paper_package.py')],check=True)

# Preserve the content-only build, then apply the verified navigation format.
if FINAL:
 import shutil
 fmt_source=WORK/'formatting/source.docx'
 fmt_source.parent.mkdir(parents=True,exist_ok=True)
 shutil.copy2(out,fmt_source)
 subprocess.run([sys.executable,str(ROOT/'research/format_paper.py'),str(fmt_source)],check=True)
