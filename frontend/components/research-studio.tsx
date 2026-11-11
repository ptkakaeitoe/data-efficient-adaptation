"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, ArrowDownToLine, ArrowRight, BookOpen, Check, CheckCircle2, ChevronRight, Database, FileText, FlaskConical, Layers3, LoaderCircle, Play, RefreshCw, Search, ShieldCheck, Square, Terminal, WandSparkles } from "lucide-react";
import { api, post, type Dataset } from "@/lib/api";
import { comparisonComplete, datasetLabel, expectedEvaluations, experimentLabel, mainComparisonMessage, preferredDataset, preferredProtocol, splitName, stageName, conditionName, type Prediction, type Protocol, type QA, type ResearchJob, type ResearchState } from "@/lib/research";

const empty: ResearchState = {question: "", datasets: [], protocols: [], runs: [], jobs: [], models: {}, runtime_ready: false, summary: {}};
const tabs = [{id:"overview", label:"Overview", icon:Layers3}, {id:"datasets",label:"Examples",icon:Database}, {id:"experiments",label:"Compare",icon:FlaskConical}, {id:"results",label:"Results",icon:Activity}, {id:"answers",label:"Model",icon:WandSparkles}, {id:"paper",label:"Paper",icon:BookOpen}, {id:"activity",label:"Activity",icon:Terminal}] as const;
type Screen = typeof tabs[number]["id"];
const count = (n: number) => new Intl.NumberFormat("en").format(n);
const pct = (n: number | null | undefined) => n == null ? "—" : `${(n * 100).toFixed(1)}%`;
const running = (job: ResearchJob) => ["queued", "running"].includes(job.status);
const date = (value: string) => new Date(value).toLocaleString();

export default function ResearchStudio() {
  const [screen, setScreen] = useState<Screen>("overview");
  const [state, setState] = useState(empty);
  const [online, setOnline] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const refreshLock = useRef(false);
  const previousScreen = useRef<Screen>("overview");
  const [sourcesLoading, setSourcesLoading] = useState(false);
  const [connectedOnce, setConnectedOnce] = useState(false);
  const [connectionError, setConnectionError] = useState("");
  const [recordsLoading, setRecordsLoading] = useState(false);
  const [predictionsLoading, setPredictionsLoading] = useState(false);
  const actionLock = useRef(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [corpora, setCorpora] = useState<Dataset[]>([]);
  const [source, setSource] = useState("");
  const [datasetId, setDatasetId] = useState("");
  const [experimentDatasetId, setExperimentDatasetId] = useState("");
  const [creatingExperiment, setCreatingExperiment] = useState(false);
  const [protocolId, setProtocolId] = useState("");
  const [split, setSplit] = useState("train");
  const [page, setPage] = useState<{items: QA[]; total: number}>({items:[],total:0});
  const [offset, setOffset] = useState(0);
  const [query, setQuery] = useState("");
  const [runId, setRunId] = useState("");
  const [predictions, setPredictions] = useState<Prediction[]>([]);
  const [predictionLimit, setPredictionLimit] = useState(10);
  const [logsId, setLogsId] = useState("");
  const [logs, setLogs] = useState("");
  const [settings, setSettings] = useState({name:"Myanmar augmentation comparison",token_budget:16384,stage:"pilot",seeds:"17",rank:8});
  const [sizes, setSizes] = useState({train_articles:160,validation_articles:40,test_articles:80});
  const [answer, setAnswer] = useState({model:"smollm2",prompt:"Explain machine learning in one sentence.",context:"",run_id:"",max_tokens:256});
  const [answerJob, setAnswerJob] = useState("");
  const [sources, setSources] = useState<{title:string;url:string;year:number;authors?:string[];supported_claims?:string[];limitations?:string[]}[]>([]);
  const refresh = useCallback(async () => {
    try { const data = await api<ResearchState>("/research/state"); setState(data); setOnline(true); setConnectedOnce(true); setConnectionError(""); }
    catch (e) {setOnline(false); setConnectionError((e as Error).message);}
  }, []);
  useEffect(() => { let stop=false; let timer: ReturnType<typeof setTimeout>; const poll=async()=>{await refresh();if(!stop)timer=setTimeout(poll,3000);}; void poll(); return()=>{stop=true;clearTimeout(timer);};},[refresh]);
  useEffect(()=>{void api<Dataset[]>("/datasets").then(rows=>{setCorpora(rows);setSource(current=>rows.some(r=>r.id===current&&r.kind==="prepared")?current:rows.find(r=>r.kind==="prepared")?.id||"");}).catch(e=>setError(e.message));},[]);
  useEffect(() => {
    const preferred = preferredDataset(state);
    if (!datasetId && preferred) setDatasetId(preferred.id);
    if (!experimentDatasetId && preferred && preferred.data_schema !== "new_fact_augmentation_v1") setExperimentDatasetId(preferred.id);
    if (!protocolId) setProtocolId(preferredProtocol(state)?.id || "");
  }, [state, datasetId, experimentDatasetId, protocolId]);
  useEffect(()=>{if(notice){const t=setTimeout(()=>setNotice(""),6000);return()=>clearTimeout(t);}},[notice]);
  useEffect(()=>{
    if(!datasetId||screen!=="datasets")return;
    const c=new AbortController();
    setRecordsLoading(true); setPage({items:[],total:0});
    void api<{items:QA[];total:number}>(`/research/datasets/${datasetId}/records?${new URLSearchParams({split,offset:String(offset),limit:"10",q:query})}`,{signal:c.signal}).then(r=>{if(!c.signal.aborted)setPage(r);}).catch(e=>{if(!c.signal.aborted)setError(e.message);}).finally(()=>{if(!c.signal.aborted)setRecordsLoading(false);});
    return()=>c.abort();
  },[datasetId,screen,split,offset,query]);
  useEffect(()=>{setPredictions([]);setPredictionLimit(10);if(!runId){setPredictionsLoading(false);return;}const c=new AbortController();setPredictionsLoading(true);void api<Prediction[]>(`/research/runs/${runId}/predictions`,{signal:c.signal}).then(rows=>{if(!c.signal.aborted)setPredictions(rows);}).catch(e=>{if(!c.signal.aborted)setError(e.message);}).finally(()=>{if(!c.signal.aborted)setPredictionsLoading(false);});return()=>c.abort();},[runId]);
  useEffect(()=>{if(!logsId)return;let stopped=false;const get=()=>api<{text:string}>(`/jobs/${logsId}/logs`).then(r=>{if(!stopped)setLogs(r.text);}).catch(e=>{if(!stopped)setLogs(e.message);});void get();const t=setInterval(get,2500);return()=>{stopped=true;clearInterval(t);};},[logsId]);
  useEffect(() => {
    const syncScreen = () => {
      const id = window.location.hash.slice(1);
      if (id === "research-main") return;
      setScreen(tabs.some(tab => tab.id === id) ? id as Screen : "overview");
    };
    syncScreen();
    window.addEventListener("popstate", syncScreen);
    window.addEventListener("hashchange", syncScreen);
    return () => {
      window.removeEventListener("popstate", syncScreen);
      window.removeEventListener("hashchange", syncScreen);
    };
  }, []);
  useEffect(() => {
    if (previousScreen.current !== screen) {
      document.getElementById("research-title")?.focus({preventScroll: true});
      window.scrollTo({top: 0});
      previousScreen.current = screen;
    }
  }, [screen]);
  useEffect(() => {
    if (screen !== "paper") return;
    const controller = new AbortController();
    setSourcesLoading(true);
    void api<{references?: typeof sources; items?: typeof sources} | typeof sources>("/research/literature", {signal: controller.signal})
      .then(result => {if (!controller.signal.aborted) setSources(Array.isArray(result) ? result : result.references || result.items || []);})
      .catch(error => {if (!controller.signal.aborted) setError(error.message);})
      .finally(() => {if (!controller.signal.aborted) setSourcesLoading(false);});
    return () => controller.abort();
  }, [screen]);
  async function manualRefresh() {
    if (refreshLock.current) return;
    refreshLock.current = true;
    setRefreshing(true);
    try {await refresh();} finally {setRefreshing(false); refreshLock.current = false;}
  }
  async function action(key:string, task:()=>Promise<void>){if(actionLock.current)return;actionLock.current=true;setBusy(key);setError("");try{await task();await refresh();}catch(e){setError((e as Error).message);}finally{setBusy("");actionLock.current=false;}}
  const active=state.jobs.find(running), dataset=state.datasets.find(d=>d.id===datasetId), protocol=state.protocols.find(p=>p.id===protocolId);
  const qualityDataset=dataset?.data_schema==="new_fact_augmentation_v1";
  const selectedRuns=state.runs.filter(r=>r.protocol_id===protocolId&&r.status==="completed"), summary=state.summary[protocolId]||[];
  const output=state.jobs.find(j=>j.id===answerJob), ready=online&&!busy;
  const modelReady = !!state.models[answer.model === "qwen" ? "teacher" : "student"];
  const generating = !!output && running(output);
  const go = (next: Screen) => {
    if (next !== screen) window.history.pushState(null, "", `#${next}`);
    setScreen(next);
    setError("");
  };
  const runtimeBlocker = !online ? "The local service is offline. Start it to continue." : active ? "Wait for the active job to finish." : !state.runtime_ready ? "Install the local research tools first (see README)." : "";
  const showSetup = creatingExperiment || !state.protocols.length;
  const standardDatasets = state.datasets.filter(d => d.data_schema !== "new_fact_augmentation_v1");
  const newDataset = standardDatasets.find(d => d.id === experimentDatasetId);
  const completedCount = (p: Protocol) => state.runs.filter(r => r.protocol_id === p.id && r.status === "completed").length;
  const openResults = (p: Protocol) => {setProtocolId(p.id); setRunId(""); go("results");};
  const inspectRun = (id: string) => {setRunId(id); requestAnimationFrame(() => document.getElementById("answer-examples")?.scrollIntoView({block: "start"}));};
  const start=(p:Protocol)=>action("run",async()=>{await post("/research/run",{protocol_id:p.id,condition:"all"});setNotice("Training started. Watch progress here, then open Results.");go("activity");});
  const jobRow=(job:ResearchJob)=><div className="job-row" key={job.id}><div className="job-icon train"><FlaskConical size={18}/></div><div className="job-description"><strong>{job.name}</strong><span>{job.message||date(job.created_at)}</span>{job.error&&<p className="inline-error">{job.error}</p>}</div><span className={`research-status ${job.status}`}>{job.status}</span><button className="icon-button" aria-label={`View logs for ${job.name}`} onClick={()=>{setLogs("");setLogsId(job.id);}}><Terminal size={17}/></button>{running(job)&&<button className="icon-button cancel" disabled={!ready} aria-label={`Cancel ${job.name}`} onClick={()=>void action("cancel",async()=>{await post(`/jobs/${job.id}/cancel`,{});})}><Square size={15}/></button>}</div>;
  return <div className="studio-shell research-shell">
    <a className="research-skip" href="#research-main">Skip to content</a><aside className="sidebar"><a className="brand" href="/"><div className="brand-mark"><FlaskConical size={22}/></div><span>model<span className="brand-light">studio</span></span></a><div className="research-project"><strong>Learning from less data</strong></div><nav aria-label="Research navigation">{tabs.map(t=><a key={t.id} href={`#${t.id}`} aria-current={screen===t.id?"page":undefined} className={`nav-item ${screen===t.id?"selected":""}`} onClick={e=>{e.preventDefault();go(t.id);}}><t.icon size={18}/><span>{t.label}</span>{t.id==="activity"&&active&&<span className="nav-live"/>}</a>)}</nav><label className="research-mobile-nav"><span className="sr-only">Research navigation</span><select value={screen} onChange={e=>go(e.target.value as Screen)}>{tabs.map(tab=><option key={tab.id} value={tab.id}>{tab.label}</option>)}</select></label><div className="research-sidebar-foot"><a href="/legacy">Original training studio <ChevronRight size={14}/></a></div></aside>
    <main id="research-main" tabIndex={-1}><header className="topbar"><div className="breadcrumb">Research <ChevronRight size={13}/><strong>{tabs.find(t=>t.id===screen)?.label}</strong></div><div className="topbar-right"><span role="status" className={`connection ${online?"online":"offline"}`}><i/>{online?"Connected":connectionError?"Backend offline":"Connecting…"}</span><button className="icon-button" aria-label={refreshing?"Refreshing workspace":"Refresh research workspace"} disabled={refreshing} onClick={()=>void manualRefresh()}><RefreshCw className={refreshing?"spin":""} size={16}/></button></div></header><div className="page-content">
      {connectionError&&<div className="error-banner" role="alert"><span>{connectionError}{connectedOnce?" Displaying the last received state.":""}</span><button className="text-button" disabled={refreshing} onClick={()=>void manualRefresh()}>{refreshing?"Retrying…":"Retry"}</button></div>}{error&&<div className="error-banner" role="alert"><span>{error}</span><button className="text-button" onClick={()=>setError("")}>Dismiss</button></div>}{notice&&<div className="toast" role="status"><Check size={17}/>{notice}</div>}
      {active&&<div className="research-live" role="status"><LoaderCircle className="spin" size={17}/><span>{active.message||active.name}</span><strong>{Math.round(active.progress*100)}%</strong><button onClick={()=>go("activity")}>View activity <ArrowRight size={14}/></button></div>}
      {screen === "overview" && <>
        <Heading title="Learning from less data"/>
        <p className="research-intro">This study asks whether an AI answers questions better by repeating the same examples or by adding AI-written questions.</p>
        <section className="research-next-step">
          <div><h2>{active ? "Work is in progress" : state.runs.length ? "Start with the results" : state.datasets.length ? "Your examples are ready" : "Start with training examples"}</h2>
            <p>{active ? "Check progress before starting another task." : state.runs.length ? "You already have completed evaluations. There is no need to train again to explore them." : state.datasets.length ? "Look through the questions, then set up a trial comparison." : "Create questions and expected answers from a collection of articles."}</p></div>
          <button className="primary" onClick={() => go(active ? "activity" : state.runs.length ? "results" : "datasets")}>
            {active ? "View progress" : state.runs.length ? "View results" : "Explore examples"}<ArrowRight size={16}/>
          </button>
        </section>
        <div className="research-overview-grid">
          <section className="panel"><div className="panel-heading"><h2>Explore the study</h2></div>
            <div className="research-workflow">{[
              {n:"01", title:"Examples", text:"See the passages, questions, and expected answers.", screen:"datasets"},
              {n:"02", title:"Compare", text:"Choose how to train, or open an existing comparison.", screen:"experiments"},
              {n:"03", title:"Results", text:"Understand the scores and read actual model answers.", screen:"results"},
            ].map(step => <button key={step.n} onClick={() => go(step.screen as Screen)}>
              <span>{step.n}</span><div><h3>{step.title}</h3><p>{step.text}</p></div><ArrowRight size={16}/>
            </button>)}</div>
          </section>
          <section className="panel"><div className="panel-heading"><h2>Model</h2></div>
            <p className="research-prose">Generate text with SmolLM2 or Qwen.</p>
            <button className="secondary research-inline-action" onClick={() => go("answers")}>Model <ArrowRight size={16}/></button>
            <div className="research-quiet-links"><button className="text-button" onClick={() => go("paper")}>Paper</button><button className="text-button" onClick={() => go("activity")}>Activity</button></div>
          </section>
        </div>
      </>}
      {screen === "datasets" && <>
        <Heading title="Examples"/>
        <p className="research-intro">Each example has a passage to read, a question, and an expected answer.</p>
        {dataset && <>
          <label className="research-select">Question set<select value={datasetId} onChange={e => {setDatasetId(e.target.value); setOffset(0);}}>{state.datasets.map(d => <option key={d.id} value={d.id}>{datasetLabel(d)}</option>)}</select></label>
          <div className="research-data-summary"><span>{count(Object.values(dataset.counts).reduce((a,b) => a+b,0))} original questions</span><span>{dataset.variants} {qualityDataset ? "extra questions" : "rewritten questions"}</span><span>{dataset.audit.human_reviewed} human reviewed</span></div>
          <p className="research-caution">Expected answers are AI-generated. Automatic checks do not replace human review.</p>
          <section className="panel research-record-panel" aria-busy={recordsLoading}>
            <div className="research-record-controls"><label>Show<select value={split} onChange={e => {setSplit(e.target.value); setOffset(0);}}>{["train","limited","variants","validation","test"].map(value => <option key={value} value={value}>{splitName(value)}</option>)}</select></label>
              <label className="research-search"><Search size={16}/><input aria-label="Search examples" placeholder="Search questions, answers, or articles" maxLength={200} value={query} onChange={e => {setQuery(e.target.value); setOffset(0);}}/></label></div>
            <p className="research-filter-help">{split === "train" ? "Examples available for teaching the model. The limited-data methods use only the small subset." : split === "limited" ? "The same 25% of training articles used by both limited-data methods." : split === "variants" ? qualityDataset ? "Extra questions about different facts in the same training passages." : "AI-written versions of the original training questions, with the same expected answer." : split === "validation" ? "Practice questions used to check trial runs. They are not used for training." : "Questions reserved for final evaluation, not training or trial selection."}</p>
            {recordsLoading && <Empty text="Loading examples…" loading/>}
            {!recordsLoading && !page.items.length && <Empty text="No examples match. Try another group or clear the search."/>}
            {page.items.map(row => <article className="research-qa" key={row.id}>
              <div><span className="research-chip">{row.topic}</span><span>{row.title}</span></div>
              <h3>{row.question}</h3><p className="research-gold">Expected answer <strong>{row.answer}</strong></p>
              <details className="research-passage" open><summary>Passage the model reads</summary><p className="research-context">{row.context}</p></details>
              <footer><a href={row.url} target="_blank" rel="noreferrer">Read source article ↗</a><details className="research-record-details"><summary>Example details</summary><p>{row.id} · {row.review_status.replaceAll("_"," ")}{row.parent_id ? ` · Original example: ${row.parent_id}` : ""}</p></details></footer>
            </article>)}
            <div className="dataset-pagination"><span>{page.total ? offset+1 : 0}–{Math.min(offset+10,page.total)} of {page.total} examples</span><div><button className="secondary small" disabled={recordsLoading || !offset} onClick={() => setOffset(Math.max(0,offset-10))}>Previous</button><button className="secondary small" disabled={recordsLoading || offset+10>=page.total} onClick={() => setOffset(offset+10)}>Next</button></div></div>
          </section>
          <details className="research-help"><summary>How was this question set checked?</summary><div>
            {qualityDataset ? <><p>Extra questions use the same training passages. They may have different answers from the original questions.</p><ul><li>Same source passage: {dataset.audit.same_parent_context_and_provenance ? "passed" : "review needed"}</li><li>Training passages only: {dataset.audit.limited_train_only ? "passed" : "review needed"}</li><li>Different answer spans: {dataset.audit.new_answer_spans ? "passed" : "review needed"}</li></ul><p>The same AI generates and checks the answers, so its checks are correlated. No human semantic verification is claimed.</p></> : <ul><li>Articles kept separate between training and evaluation: {!!dataset.audit.article_overlap && Object.values(dataset.audit.article_overlap).every(n => n===0) ? "passed" : "review needed"}</li><li>Expected answers appear in the source text: {dataset.audit.answer_containment ? "passed" : "review needed"}</li><li>AI rewrites use training examples only: {dataset.audit.train_only_variants ? "passed" : "review needed"}</li></ul>}
            <details><summary>Technical record and file fingerprints</summary><pre>{JSON.stringify({id:dataset.id,originals:dataset.originals_sha256,variants:dataset.variants_sha256,audit:dataset.audit},null,2)}</pre></details>
          </div></details>
        </>}
        <details className="research-help research-create-data" open={!state.datasets.length}>
          <summary>Create a new question set</summary>
          <form className="research-form research-narrow" onSubmit={e => {e.preventDefault(); void action("prepare",async () => {await post("/research/prepare",{dataset_id:source,...sizes,seed:2026}); setNotice("Question creation started. Follow it in Activity."); go("activity");});}}>
            <div className="form-body"><label>Article collection<select value={source} onChange={e => setSource(e.target.value)}>{corpora.filter(c => c.kind==="prepared").map(c => <option key={c.id} value={c.id}>{c.name} · {count(c.paragraphs)} paragraphs</option>)}</select></label>
              <p className="research-prose">An AI creates one question and answer per article, then rewrites questions from a small training subset.</p>
              <details className="research-help"><summary>Change question-set size</summary><div className="research-size-grid">{([['train_articles','Learning',16,2000],['validation_articles','Practice checks',8,100],['test_articles','Final test',16,150]] as const).map(([key,label,min,max]) => <label key={key}>{label} articles<input required type="number" min={min} max={max} value={sizes[key]} onChange={e => setSizes({...sizes,[key]:Number(e.target.value)})}/></label>)}</div></details>
              <p className="training-note">A fixed 25% of training articles can have up to two accepted rewrites each. Filtering may retain fewer. AI-generated labels still need human review.</p>
            </div><div className="form-footer"><span>{runtimeBlocker || (!source ? "Add an article collection in the original training studio first." : !state.models.teacher ? "Download the question-writing model first (see README)." : "This creates data; it does not train the model.")}</span>
              <button className="primary" disabled={!ready || !!active || !state.runtime_ready || !source || !state.models.teacher}>{busy==="prepare" ? <LoaderCircle className="spin" size={16}/> : <Play size={15}/>} {busy==="prepare" ? "Creating…" : "Create question set"}</button>
            </div>
          </form>
        </details>
      </>}
      {screen === "experiments" && <>
        <Heading title="Compare" actions={state.protocols.length>0 && <button className={showSetup ? "secondary" : "primary"} onClick={() => setCreatingExperiment(!showSetup)}>{showSetup ? "Back to saved comparisons" : "New comparison"}</button>}/>
        {!showSetup && <p className="research-intro">Open a saved comparison to see its results. Start a new one only when you want to train again.</p>}
        {showSetup ? <div className="research-two-col">
          <form className="panel research-form" onSubmit={e => {e.preventDefault(); void action("register",async () => {
            const seeds = settings.seeds.split(',').map(value => Number(value.trim()));
            if (!settings.seeds.trim() || seeds.some(seed => !Number.isInteger(seed) || seed<0 || seed>=2**31) || new Set(seeds).size!==seeds.length || seeds.length>5) throw new Error("Enter one to five different whole-number seeds, separated by commas.");
            const saved = await post<Protocol>("/research/protocols",{...settings,dataset_id:experimentDatasetId,seeds});
            setProtocolId(saved.id); setCreatingExperiment(false); setNotice("Comparison saved. Choose Start training when you are ready.");
          });}}>
            <div className="panel-heading"><h2>Set up a comparison</h2></div><div className="form-body">
              <label>Comparison name<input required maxLength={100} value={settings.name} onChange={e => setSettings({...settings,name:e.target.value})}/></label>
              <label>Question set<select required value={experimentDatasetId} onChange={e => setExperimentDatasetId(e.target.value)}><option value="" disabled>Choose your training examples</option>{standardDatasets.map(d => <option key={d.id} value={d.id}>{datasetLabel(d)}</option>)}</select></label>
              <label>What do you want to do?<select value={settings.stage} onChange={e => {const pilot=e.target.value==="pilot"; setSettings({...settings,stage:e.target.value,token_budget:pilot?16384:262144,seeds:pilot?"17":"17,42,2026"});}}><option value="pilot">Try a small comparison first</option><option value="main">Run the final evaluation</option></select></label>
              <p className="training-note">{settings.stage==="pilot" ? "A trial uses practice questions (validation), not the final test. It is the recommended starting point." : "A final evaluation uses held-out test questions. Choose your settings before seeing those answers or scores."}</p>
              <details className="research-help"><summary>Advanced training settings</summary><div className="form-body">
                <label>Training budget (tokens)<input required type="number" min={4096} max={2097152} step={1024} value={settings.token_budget} onChange={e => setSettings({...settings,token_budget:Number(e.target.value)})}/><span className="research-field-hint">Tokens are pieces of text. Each method processes the same amount.</span></label>
                <label>Repeatability numbers (seeds)<input required value={settings.seeds} onChange={e => setSettings({...settings,seeds:e.target.value})}/><span className="research-field-hint">Each number repeats training with different randomness. Keep the same numbers for each method.</span></label>
                <label>Adaptation size (LoRA rank)<input required type="number" min={2} max={32} value={settings.rank} onChange={e => setSettings({...settings,rank:Number(e.target.value)})}/><span className="research-field-hint">Controls how many small training adjustments the model can learn. The default is 8.</span></label>
                <p className="training-note">Same starting model each time. Context: 512 tokens. Batch size: 2. Learning rate: 0.0001. The final fixed-budget model is evaluated.</p>
              </div></details>
            </div><div className="form-footer"><span>{!online ? "The local service is offline." : !standardDatasets.length ? "Create a standard question set first. New-question follow-ups use their saved comparisons." : !newDataset ? "Choose a question set." : !state.models.student ? "Download the model first (see README)." : "Saving fixes these settings. Training does not start yet."}</span><button className="primary" disabled={!ready || !newDataset || !state.models.student}>{busy==="register" ? <><LoaderCircle className="spin" size={15}/> Saving…</> : <>Save comparison <ArrowRight size={15}/></>}</button></div>
          </form>
          <section className="panel"><div className="panel-heading"><h2>What gets compared?</h2></div><div className="research-condition-list">
            <div><h3>Repeat the same examples</h3><p>Train on a small subset of the original questions, repeating them until the budget is used.</p></div>
            <div><h3>Add AI-written questions</h3><p>Mix original questions with rewrites from the same small subset.</p></div>
            <div><h3>Use all available examples</h3><p>Use the full training set with the same budget, as a reference.</p></div>
            <div><h3>Before extra training</h3><p>Check the starting model too, so you can see what changed.</p></div>
          </div></section>
        </div> : <section className="panel">
          <div className="panel-heading"><h2>Saved comparisons</h2><span>{state.protocols.length}</span></div>
          {runtimeBlocker && <p className="training-note">{runtimeBlocker} Existing results are still available.</p>}
          {state.protocols.map(p => {const complete=comparisonComplete(p,state.runs); return <article className="research-protocol" key={p.id}>
            <div><strong>{p.config.name}</strong><span>{stageName(p.config.stage)} · {complete ? "Complete" : `${completedCount(p)} of ${expectedEvaluations(p).length} evaluations finished`}</span>
              {p.config.engine==="mlx_quality_v1" && <p className="research-field-hint">Follow-up using new questions from the same passages. Validation only.</p>}
              <details className="research-record-details"><summary>Saved settings</summary><p>{count(p.config.token_budget)} tokens per method · {p.config.seeds.length} training repeat{p.config.seeds.length===1?"":"s"}</p><p>Repeatability numbers: {p.config.seeds.join(", ")}</p><code>{p.id} · {p.config_sha256.slice(0,12)}</code></details>
            </div>
            <button className="secondary" onClick={() => openResults(p)}>View results <ArrowRight size={14}/></button>
            {!complete && <button className="secondary" disabled={!ready || !!active || !state.runtime_ready || !state.models.student} onClick={() => void start(p)}><Play size={14}/>{busy==="run" ? "Starting…" : completedCount(p) ? "Continue training" : "Start training"}</button>}
          </article>;})}
        </section>}
      </>}
      {screen === "results" && <>
        <Heading title="Results" actions={protocol && <a className="secondary" href={`/api/research/protocols/${protocol.id}/export?format=csv`}><ArrowDownToLine size={16}/> Download scores</a>}/>
        <label className="research-select">Which comparison?<select value={protocolId} onChange={e => {setProtocolId(e.target.value); setRunId("");}}><option value="" disabled>Choose a comparison</option>{["main","pilot"].map(stage => <optgroup key={stage} label={stage==="main"?"Final tests":"Trials · validation only"}>{state.protocols.filter(p=>p.config.stage===stage).map(p=><option key={p.id} value={p.id}>{experimentLabel(p)}</option>)}</optgroup>)}</select></label>
        {!protocol ? <Empty text="No saved comparison yet. Create one in Compare, then start training."/> : <>
          <section className="research-result-guide"><h2>{protocol.config.stage==="pilot" ? "This is a trial, not a final result" : "What the scores say"}</h2>
            <p>{mainComparisonMessage(protocol,state.runs,summary)}</p>
            <p className="research-caution">{protocol.config.stage==="pilot" ? protocol.config.engine==="mlx_quality_v1" ? "New questions from the same passages. One validation seed only; no held-out test conclusion." : "Practice-question scores are kept separate from final-test scores." : "This is a measured score difference, not a significance test or a claim about general factual accuracy."}</p>
          </section>
          <section className="panel"><div className="panel-heading"><h2>{protocol.config.stage==="pilot" ? "Trial scores" : "Scores by training method"}</h2><span>Higher scores mean closer matches to the expected answers</span></div>
            {(protocol.config.stage==="pilot" ? selectedRuns.length>0 : summary.length>0) ? <div className="table-scroll" role="region" aria-label="Comparison summary table" tabIndex={0}><table className="dataset-table research-score-table" role="table"><thead><tr role="row"><th role="columnheader" scope="col">Training method</th><th role="columnheader" scope="col">Answer match</th><th role="columnheader" scope="col">Word overlap (F1)</th><th role="columnheader" scope="col">Explore</th></tr></thead>
              <tbody>{protocol.config.stage==="pilot" ? selectedRuns.map(run=><tr role="row" key={run.id}><td role="cell"><strong>{conditionName(run.condition)}</strong><small className="research-table-note">Repeatability number: {run.seed}</small></td><td role="cell" data-label="Answer match">{pct(run.validation?.exact_match)}</td><td role="cell" data-label="Word overlap (F1)">{pct(run.validation?.token_f1)}</td><td role="cell"><button className="text-button" onClick={()=>inspectRun(run.id)}>See answers <ArrowRight size={14}/></button></td></tr>) : summary.map(row=><tr role="row" key={row.condition}><td role="cell"><strong>{conditionName(row.condition)}</strong></td><td role="cell" data-label="Answer match">{pct(row.exact_match)}{row.exact_match_sd!=null&&<small className="research-sd"> ± {(row.exact_match_sd*100).toFixed(1)}</small>}</td><td role="cell" data-label="Word overlap (F1)">{pct(row.token_f1)}{row.token_f1_sd!=null&&<small className="research-sd"> ± {(row.token_f1_sd*100).toFixed(1)}</small>}</td><td role="cell"><button className="text-button" disabled={!selectedRuns.some(run=>run.condition===row.condition)} onClick={()=>{const run=selectedRuns.find(run=>run.condition===row.condition);if(run)inspectRun(run.id);}}>See answers <ArrowRight size={14}/></button></td></tr>)}</tbody></table></div> : <Empty text="No completed evaluations yet. Open Compare to start training."/>}
          </section>
          <details className="research-help"><summary>What do these scores mean?</summary><div className="research-metric-guide">
            <p><strong>Answer match (exact match)</strong> is the share of answers matching the expected answer after ignoring capitalization, punctuation, articles, and extra spaces.</p>
            <p><strong>Word overlap (token F1)</strong> gives partial credit when only some words match. It uses the same text normalization.</p>
            <p><strong>±</strong> shows variation across training repeats, in percentage points (sample standard deviation). It is not a confidence interval. The starting model is evaluated once.</p>
            <p>Expected answers were generated by AI. Automatic scores do not establish human factuality or semantic correctness.</p>
          </div></details>
          {runId && <section id="answer-examples" className="panel research-answer-examples" aria-busy={predictionsLoading}>
            <div className="panel-heading"><h2>Actual model answers</h2><button className="text-button" onClick={()=>setRunId("")}>Close answers</button></div>
            <label className="research-select">Evaluation to inspect<select value={runId} onChange={e=>setRunId(e.target.value)}>{selectedRuns.map(run=><option key={run.id} value={run.id}>{conditionName(run.condition)} · repeatability number {run.seed}</option>)}</select></label>
            {predictionsLoading&&<Empty text="Loading answers…" loading/>}{!predictionsLoading&&!predictions.length&&<Empty text="No saved answers are available for this evaluation."/>}
            {predictions.slice(0,predictionLimit).map(prediction=><article className="research-prediction" key={prediction.id}><div><h3>{prediction.question}</h3><span className={`research-chip ${prediction.exact_match?"pass":""}`}>{prediction.exact_match?"Answer matches":`Word overlap ${pct(prediction.token_f1)}`}</span></div><p><span>Expected</span>{prediction.answer}</p><p><span>Model said</span>{prediction.prediction||"[No answer returned]"}</p><small>{prediction.title}</small></article>)}
            {!predictionsLoading&&predictions.length>0&&<div className="dataset-pagination"><span>Showing {Math.min(predictionLimit,predictions.length)} of {predictions.length} answers</span>{predictionLimit<predictions.length&&<button className="secondary" onClick={()=>setPredictionLimit(limit=>limit+10)}>Show 10 more</button>}</div>}
          </section>}
          <details className="research-help"><summary>Every evaluation, training costs, and technical export</summary><div>
            <div className="table-scroll" role="region" aria-label="Run ledger table" tabIndex={0}><table className="dataset-table"><thead><tr><th scope="col">Training method</th><th scope="col">Seed</th><th scope="col">Evaluation</th><th scope="col">Answer match</th><th scope="col">Word overlap</th><th scope="col">Training time</th><th scope="col">Peak MLX memory</th><th scope="col">Tokens processed</th></tr></thead><tbody>{selectedRuns.map(run=>{const scores=protocol.config.stage==="pilot"?run.validation:run.test;return <tr key={run.id}><td>{conditionName(run.condition)}</td><td>{run.seed}</td><td>{protocol.config.stage==="pilot"?"Practice checks":"Final test"}</td><td>{pct(scores?.exact_match)}</td><td>{pct(scores?.token_f1)}</td><td>{run.train_seconds?`${(run.train_seconds/60).toFixed(1)} min`:"—"}</td><td>{run.peak_memory_gb?.toFixed(2)??"—"} GB</td><td>{count(run.processed_tokens)}</td></tr>;})}</tbody></table></div>
            <p>{count(protocol.config.token_budget)} training tokens per method and repeat. Tokens include prompts, not just the expected answers.</p>
            <a className="secondary" href={`/api/research/protocols/${protocol.id}/export`} target="_blank" rel="noreferrer"><FileText size={16}/> Open full evidence (JSON)</a>
          </div></details>
        </>}
      </>}
      {screen === "answers" && <>
        <Heading title="Model"/>
        <p className="research-intro">Generate locally with SmolLM2 or Qwen.</p>
        <div className="research-two-col"><form className="panel research-form" onSubmit={e=>{e.preventDefault(); if(!answer.prompt.trim()) {setError("Enter a prompt."); return;} void action("answer",async()=>{const job=await post<ResearchJob>("/research/generate",{...answer,run_id:answer.run_id||null});setAnswerJob(job.id);});}}>
          <div className="form-body"><label>Model<select value={answer.run_id ? `run:${answer.run_id}` : answer.model} onChange={e=>{const value=e.target.value;setAnswer({...answer,model:value==="qwen"?"qwen":"smollm2",run_id:value.startsWith("run:")?value.slice(4):""});}}>
              <option value="smollm2" disabled={!state.models.student}>SmolLM2 · 135M</option><option value="qwen" disabled={!state.models.teacher}>Qwen 2.5 · 1.5B</option>
              {state.protocols.map(p=><optgroup key={p.id} label={`Trained SmolLM2 · ${experimentLabel(p)}`}>{state.runs.filter(run=>run.protocol_id===p.id&&run.condition!=="baseline"&&run.status==="completed").map(run=><option key={run.id} value={`run:${run.id}`}>{conditionName(run.condition)} · seed {run.seed}</option>)}</optgroup>)}
            </select></label>
            {answer.run_id&&<p className="research-field-hint">This checkpoint was trained to answer questions from a passage. Add one below.</p>}
            <label>Prompt<textarea name="prompt" required maxLength={6000} rows={6} value={answer.prompt} onChange={e=>setAnswer({...answer,prompt:e.target.value})} placeholder="Ask a question or describe what to write."/></label>
            <details className="research-help"><summary>Source text (optional)</summary><div><label><span className="sr-only">Source text</span><textarea name="context" maxLength={6000} rows={5} value={answer.context} onChange={e=>setAnswer({...answer,context:e.target.value})} placeholder="Paste a passage to answer from."/></label><p>Use a passage for a short, source-based answer.</p></div></details>
            {answer.context.trim()&&<p className="research-field-hint">Source added · {count(answer.context.length)} characters</p>}
            <details className="research-help"><summary>Output limit</summary><div><label>Maximum tokens<input name="max_tokens" required onInvalid={e=>e.currentTarget.closest("details")?.setAttribute("open","")} type="number" min={16} max={1024} value={answer.max_tokens} onChange={e=>setAnswer({...answer,max_tokens:Number(e.target.value)})}/></label><p>Tokens are pieces of words. Longer outputs take more time.</p></div></details>
          </div><div className="form-footer"><span>{runtimeBlocker||(!modelReady?"This model is not installed. See README.":"Runs on this computer.")}</span><button className="primary" disabled={!ready||!!active||!state.runtime_ready||!modelReady||!answer.prompt.trim()}>{busy==="answer"||generating?<LoaderCircle className="spin" size={15}/>:<Play size={15}/>} {busy==="answer"?"Starting…":generating?"Generating…":"Generate"}</button></div>
        </form><section className="panel research-answer" aria-live="polite" aria-busy={generating}><div className="panel-heading"><h2>Response</h2>{output&&<span className="research-status">{output.status}</span>}</div>
          {output&&<p className="research-response-model">{output.result.model_label || (output.config?.model==="qwen"?"Qwen":"SmolLM2")}{!!output.config?.run_id&&<> · {String(output.config.run_id)}</>}</p>}
          <div>{output?.status==="completed"?<><p>{output.result.text||"[No text returned.]"}</p>{output.result.finish_reason==="length"&&<p className="research-field-hint">Output limit reached. Increase it for a longer response.</p>}</>:output?.error?<p className="inline-error">{output.error}</p>:generating?<Empty text={output?.message||"Generating…"} loading/>:output&&["cancelled","interrupted","failed"].includes(output.status)?<Empty text={`Generation ${output.status}. Try again.`}/>:<Empty text="Enter a prompt, then select Generate."/>}</div>
          {generating&&<button className="secondary research-inline-action" disabled={!ready} onClick={()=>void action("cancel",async()=>{await post(`/jobs/${output.id}/cancel`,{});})}>Cancel</button>}
          <footer>Models can be wrong. Verify important answers.</footer>
        </section></div>
      </>}
      {screen === "paper" && <>
        <Heading title="Paper"/>
        <div className="research-two-col"><section className="panel research-form"><div className="panel-heading"><h2>Research paper</h2></div><div className="research-chapters">{["Introduction","Literature Review","Research Methodology","Results and Discussion","Conclusion"].map((title,index)=><div key={title}><span>0{index+1}</span><strong>{title}</strong></div>)}</div><div className="form-body"><p className="training-note">The paper distinguishes trial findings from final results and discloses AI-generated labels.</p><a className="primary" href="/api/research/paper" download><ArrowDownToLine size={16}/> Download paper</a></div></section>
          <section className="panel"><div className="panel-heading"><h2>Data behind the paper</h2></div><p className="research-prose">The results include saved settings, scores, and actual model answers. Technical exports retain the file fingerprints and model versions needed to reproduce the study.</p><button className="secondary research-inline-action" onClick={()=>go("results")}>Open results <ArrowRight size={15}/></button></section>
        </div><section className="panel"><div className="panel-heading"><h2>References</h2><span>{sources.length} sources</span></div>{sources.map((source,index)=><article className="research-source" key={source.url||index}><span>{source.year}</span><div><a href={source.url} target="_blank" rel="noreferrer"><h3>{source.title} ↗</h3></a>{source.authors&&<p>{source.authors.join(", ")}</p>}{source.supported_claims?.[0]&&<p>{source.supported_claims[0]}</p>}</div></article>)}{sourcesLoading&&<Empty text="Loading sources…" loading/>}{!sourcesLoading&&!sources.length&&<Empty text="No sources are available."/>}</section>
      </>}
      {screen === "activity" && <>
        <Heading title="Activity"/>
        <p className="research-intro">Tasks started in this app appear here. Work started in the terminal appears in Results when complete.</p>
        <section className="panel"><div className="panel-heading"><h2>Background work</h2></div>{state.jobs.map(jobRow)}{!state.jobs.length&&<Empty text="Nothing has been started from this app yet."/>}</section>
        {active&&<section className="panel research-progress-panel"><div className="panel-heading"><h2>{active.name}</h2><span>{Math.round(active.progress*100)}%</span></div><div className="progress-track" role="progressbar" aria-label="Research job progress" aria-valuenow={Math.round(Math.max(0,Math.min(1,active.progress))*100)} aria-valuemin={0} aria-valuemax={100}><div style={{width:`${Math.max(0,Math.min(1,active.progress))*100}%`}}/></div><p>{active.message}</p>{active.metrics.length>1&&<details className="research-help"><summary>Technical training chart</summary><TrainingCurve metrics={active.metrics}/></details>}</section>}
      </>}
      {logsId&&<section className="panel research-log-panel"><div className="panel-heading"><h2>Technical log</h2><button className="text-button" onClick={()=>setLogsId("")}>Close logs</button></div><pre tabIndex={0}>{logs||"Waiting for output…"}</pre></section>}
    </div></main></div>;
}

function Heading({title,actions}:{title:string;actions?:React.ReactNode}){return <div className="page-heading"><h1 id="research-title" tabIndex={-1}>{title}</h1>{actions&&<div className="heading-actions">{actions}</div>}</div>;}
function Empty({text,loading=false}:{text:string;loading?:boolean}){return <div className="research-empty" role={loading?"status":undefined}>{loading&&<LoaderCircle className="spin" size={18} aria-hidden="true"/>}<p>{text}</p></div>;}
function TrainingCurve({metrics}:{metrics:ResearchJob["metrics"]}){const min=Math.min(...metrics.map(m=>m.train_loss)),max=Math.max(...metrics.map(m=>m.train_loss));const points=metrics.map((m,i)=>`${30+i/(metrics.length-1)*680},${180-(m.train_loss-min)/(max-min||1)*140}`).join(" ");return <figure className="research-curve"><svg viewBox="0 0 740 220" role="img" aria-label="Training loss over reported steps"><line x1="30" y1="180" x2="710" y2="180" stroke="#e5e5e5"/><polyline points={points} fill="none" stroke="currentColor" strokeWidth="2.5"/><text x="30" y="210">Step {metrics[0].step}</text><text x="630" y="210">Step {metrics.at(-1)?.step}</text><text x="30" y="22">Training loss · {metrics.at(-1)?.train_loss.toFixed(3)}</text></svg><figcaption>Answer-token training loss. This curve is not a held-out evaluation.</figcaption></figure>;}
