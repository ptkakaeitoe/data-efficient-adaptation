"use client";

import { cloneElement, isValidElement, useCallback, useEffect, useId, useRef, useState } from "react";
import { Activity, ArrowDownToLine, ArrowRight, Check, ChevronDown, ChevronRight, CircleCheck, CircleHelp, CircleX, Copy, Database, FileText, Globe2, Layers3, LoaderCircle, Play, Plus, RefreshCw, Settings2, Sparkles, Square, Terminal, Upload, WandSparkles, X } from "lucide-react";
import { api, post, type Dataset, type Job, type Overview } from "@/lib/api";
import LossChart from "./loss-chart";
import ScrapingForm from "./scraping-form";
import DatasetViewer from "./dataset-viewer";
import TrainingSetup from "./training-setup";
import ModelLibrary from "./model-library";

type Screen = "overview" | "datasets" | "models" | "training" | "generate" | "scraping" | "activity";
const navigation = [
  { id: "overview", label: "Overview", icon: Layers3 },
  { id: "datasets", label: "Datasets", icon: Database },
  { id: "training", label: "Training", icon: Activity },
  { id: "models", label: "Models", icon: Layers3 },
  { id: "generate", label: "Generate", icon: WandSparkles },
  { id: "scraping", label: "Web scraping", icon: Globe2 },
] as const;
const empty: Overview = { datasets: [], jobs: [], models: [], topics: [] };
const number = (n: number) => new Intl.NumberFormat("en", { notation: n >= 1000000 ? "compact" : "standard", maximumFractionDigits: 1 }).format(n);
const bytes = (n: number) => `${(n / 1024 / 1024).toFixed(1)} MB`;
const title = (value: string) => value.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
const active = (job: Job) => ["queued", "running"].includes(job.status);
const date = (value: string) => new Date(value).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });

export default function Studio() {
  const [screen, setScreen] = useState<Screen>("overview");
  const [data, setData] = useState<Overview>(empty);
  const [connection, setConnection] = useState<"loading" | "online" | "offline">("loading");
  const [connectionError, setConnectionError] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [datasetId, setDatasetId] = useState("");
  const [datasetSort, setDatasetSort] = useState("newest");
  const [modelId, setModelId] = useState("");
  const [previewId, setPreviewId] = useState("");
  const [viewerId, setViewerId] = useState("");
  const [trainingJobId, setTrainingJobId] = useState("");
  const [generationJobId, setGenerationJobId] = useState("");
  const [logsId, setLogsId] = useState("");
  const [logs, setLogs] = useState("");
  const [train, setTrain] = useState({ name: "Myanmar transformer v1", steps: 300, batch_size: 16, block_size: 128, embedding_dim: 128, layers: 3, heads: 4, learning_rate: 0.0003, vocab_size: 4000, eval_interval: 25, seed: 2026, device: "auto" });
  const [generation, setGeneration] = useState({ topic: "history", prompt: "Myanmar has a long history", max_tokens: 120, temperature: 0.8, top_k: 40, seed: 2026 });
  const uploadRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      const next = await api<Overview>("/overview");
      setData(next); setConnection("online"); setConnectionError("");
    } catch (reason) { setConnection("offline"); setConnectionError((reason as Error).message); }
  }, []);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => { await refresh(); if (!stopped) timer = setTimeout(poll, 2500); };
    void poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [refresh]);

  useEffect(() => {
    if (!datasetId && data.datasets.length) setDatasetId(data.datasets.find(d => d.kind === "prepared")?.id || data.datasets[0].id);
    if (!modelId && data.models.length) setModelId(data.models.find(model => model.demo?.recommended)?.id || data.models[0].id);
  }, [data, datasetId, modelId]);

  useEffect(() => {
    if (!logsId) return;
    let stopped = false;
    const load = async () => {
      try { const result = await api<{text: string}>(`/jobs/${logsId}/logs`); if (!stopped) setLogs(result.text); }
      catch (reason) { if (!stopped) setLogs((reason as Error).message); }
    };
    void load(); const timer = setInterval(load, 2500);
    return () => { stopped = true; clearInterval(timer); };
  }, [logsId]);

  useEffect(() => { if (notice) { const timer = setTimeout(() => setNotice(""), 5000); return () => clearTimeout(timer); } }, [notice]);

  useEffect(() => {
    if (!previewId && !logsId) return;
    const previous = document.activeElement as HTMLElement | null;
    const modal = document.querySelector<HTMLElement>('[role="dialog"]');
    const controls = () => Array.from(modal?.querySelectorAll<HTMLElement>('button:not(:disabled),a[href],input,select,textarea,[tabindex="0"]') || []);
    controls()[0]?.focus();
    const handle = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setPreviewId(""); setLogsId(""); }
      if (event.key === "Tab") {
        const items = controls();
        if (event.shiftKey && document.activeElement === items[0]) { event.preventDefault(); items.at(-1)?.focus(); }
        else if (!event.shiftKey && document.activeElement === items.at(-1)) { event.preventDefault(); items[0]?.focus(); }
      }
    };
    document.addEventListener("keydown", handle);
    return () => { document.removeEventListener("keydown", handle); previous?.focus(); };
  }, [previewId, logsId]);

  const sortedDatasets = [...data.datasets].sort((a, b) => {
    const byName = a.name.localeCompare(b.name);
    if (datasetSort === "name") return byName;
    if (datasetSort === "largest") return b.words - a.words || byName;
    return (datasetSort === "oldest" ? a.modified_at - b.modified_at : b.modified_at - a.modified_at) || byName;
  });
  const selectedDataset = data.datasets.find(d => d.id === datasetId);
  const selectedModel = data.models.find(m => m.id === modelId);
  const activeTrain = data.jobs.find(j => j.kind === "train" && active(j));
  const activeScrape = data.jobs.find(j => j.kind === "scrape" && active(j));
  const activeGenerate = data.jobs.find(j => j.kind === "generate" && active(j));
  const trainingJob = data.jobs.find(j => j.id === trainingJobId) || data.jobs.find(j => j.kind === "train");
  const generationJob = data.jobs.find(j => j.id === generationJobId);
  const previewDataset = data.datasets.find(d => d.id === previewId);
  const viewerDataset = data.datasets.find(d => d.id === viewerId);
  const available = connection === "online" && !busy;

  async function action(key: string, task: () => Promise<void>) {
    setBusy(key); setError("");
    try { await task(); await refresh(); } catch (reason) { setError((reason as Error).message); }
    finally { setBusy(""); }
  }
  function navigate(next: Screen) { setScreen(next); setError(""); }
  function openDataset(id: string) { setViewerId(id); setPreviewId(""); navigate("datasets"); }
  function useDataset(id: string) { setDatasetId(id); setPreviewId(""); navigate("training"); }
  async function cancel(job: Job) { await action("cancel", async () => { await post(`/jobs/${job.id}/cancel`, {}); setNotice("Job cancelled"); }); }
  function download(text: string, name: string) {
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const link = document.createElement("a"); link.href = url; link.download = name; link.click(); URL.revokeObjectURL(url);
  }
  const jobRow = (job: Job) => <div className="job-row" key={job.id}>
    <div className={`job-icon ${job.kind}`}><JobIcon kind={job.kind}/></div>
    <div className="job-description"><strong>{job.name}</strong><span>{title(job.kind)} · {date(job.created_at)}</span>{job.error && <p className="inline-error">{job.error}</p>}{job.result.errors?.length ? <p className="inline-error">{job.result.errors.length} article(s) failed; see logs for details.</p> : null}</div>
    <Status status={job.status}/>
    <button className="icon-button" title="View job logs" aria-label={`View logs for ${job.name}`} onClick={() => { setLogs(""); setLogsId(job.id); }}><Terminal size={17}/></button>
    {job.kind === "train" && <button className="icon-button" title="View training metrics" aria-label={`View training metrics for ${job.name}`} onClick={() => { setTrainingJobId(job.id); navigate("training"); }}><Activity size={17}/></button>}
    {job.kind === "generate" && job.status === "completed" && <button className="icon-button" title="View generated text" aria-label="View generated text" onClick={() => { setGenerationJobId(job.id); navigate("generate"); }}><ArrowRight size={17}/></button>}
    {active(job) && <button className="icon-button cancel" title="Cancel job" aria-label={`Cancel ${job.name}`} disabled={!!busy} onClick={() => void cancel(job)}><Square size={15}/></button>}
  </div>;

  const trainingMonitor = trainingJob && <section className="panel monitor">
    <div className="panel-heading"><div><h3>{trainingJob.name}</h3></div><Status status={trainingJob.status}/></div>
    <div className="monitor-progress"><span>{trainingJob.message}</span><strong>{Math.round(trainingJob.progress * 100)}%</strong></div><div className="progress-track"><div style={{width: `${trainingJob.progress * 100}%`}}/></div>
    {trainingJob.error && <div className="error-banner" role="alert">{trainingJob.error}</div>}
    <div className="chart-legend"><span><i/> Training loss</span><span><i className="validation"/> Validation loss</span></div>
    <LossChart metrics={trainingJob.metrics}/>
    <div className="monitor-footer"><span>{trainingJob.metrics.at(-1) ? `Validation loss ${trainingJob.metrics.at(-1)!.validation_loss.toFixed(3)}` : "Waiting for first evaluation"}</span><div><button className="text-button" onClick={() => { setLogs(""); setLogsId(trainingJob.id); }}><Terminal size={15}/> View logs</button>{active(trainingJob) && <button className="text-button cancel" disabled={!!busy} onClick={() => void cancel(trainingJob)}><Square size={12}/> Stop run</button>}{trainingJob.status === "completed" && <button className="text-button" onClick={() => { setModelId(trainingJob.id); navigate("generate"); }}>Generate text <ArrowRight size={15}/></button>}</div></div>
  </section>;

  return <div className="studio-shell">
    <aside className="sidebar">
      <a className="brand" href="/" aria-label="Model Studio home"><div className="brand-mark"><Layers3 size={22}/></div><span>model<span className="brand-light">studio</span></span></a>
      <div className="nav-caption">WORKSPACE</div>
      <nav aria-label="Main navigation">{navigation.map(item => <button key={item.id} className={`nav-item ${screen === item.id ? "selected" : ""}`} onClick={() => navigate(item.id)}><item.icon size={18}/><span>{item.label}</span>{item.id === "training" && activeTrain && <span className="nav-live"/>}</button>)}</nav>
      <div className="sidebar-divider"/>
      <button className={`nav-item ${screen === "activity" ? "selected" : ""}`} onClick={() => navigate("activity")}><Terminal size={18}/><span>Activity & logs</span>{data.jobs.filter(active).length > 0 && <small>{data.jobs.filter(active).length}</small>}</button>
    </aside>

    <main>
      <header className="topbar"><div className="breadcrumb">Workspace <ChevronRight size={13}/><strong>{screen === "scraping" ? "Web scraping" : screen === "activity" ? "Activity & logs" : title(screen)}</strong></div><div className="topbar-right"><span className={`connection ${connection}`} role="img" aria-label={connection === "online" ? "Backend connected" : connection === "loading" ? "Connecting to backend" : "Backend offline"} title={connection === "online" ? "Backend connected" : connection === "loading" ? "Connecting to backend" : "Backend offline"}>{connection === "online" ? <CircleCheck size={18}/> : connection === "loading" ? <LoaderCircle size={18} className="spin"/> : <CircleX size={18}/>}</span><button className="icon-button" onClick={() => void refresh()} aria-label="Refresh workspace"><RefreshCw size={16}/></button></div></header>
      <div className="page-content">
        {connection === "offline" && <div className="error-banner" role="alert"><div><strong>Backend unavailable</strong><p>{connectionError}</p></div><button className="secondary small" onClick={() => void refresh()}>Retry connection</button></div>}
        {error && <div className="error-banner" role="alert"><span>{error}</span><button className="icon-button" aria-label="Dismiss error" onClick={() => setError("")}><X size={16}/></button></div>}
        {screen === "models" && <ModelLibrary models={data.models} datasets={data.datasets} jobs={data.jobs} loading={connection === "loading"} onGenerate={id => { setModelId(id); navigate("generate"); }}/>} 
        {notice && <div className="toast" role="status"><Check size={17}/>{notice}</div>}

        {screen === "overview" && <>
          <PageHeading title="Overview"><button className="primary" onClick={() => navigate("training")}><Plus size={17}/> New training run</button></PageHeading>
          <div className="stats-grid"><Stat label="Available datasets" value={connection === "loading" ? "—" : String(data.datasets.length)} icon={Database}/><Stat label="Training paragraphs" value={selectedDataset ? number(selectedDataset.paragraphs) : "—"} icon={FileText}/><Stat label="Trained models" value={connection === "loading" ? "—" : String(data.models.length)} icon={Layers3}/><Stat label="Active jobs" value={connection === "loading" ? "—" : String(data.jobs.filter(active).length)} icon={Activity}/></div>
          <div className="overview-grid"><div>{trainingMonitor || <section className="panel first-run"><div className="panel-heading"><h3>Training overview</h3></div><div className="first-run-art"><Activity size={30}/></div><h3>No training runs yet</h3><button className="secondary" onClick={() => navigate("training")}><Play size={14}/> Set up training</button></section>}</div><section className="panel dataset-overview"><div className="panel-heading"><h3>Your text collection</h3><button className="icon-button" aria-label="View datasets" onClick={() => navigate("datasets")}><ArrowRight size={17}/></button></div>{data.datasets.slice(0,3).map(dataset => <button className="dataset-mini" key={dataset.id} onClick={() => useDataset(dataset.id)}><span className="dataset-mini-icon"><Database size={19}/></span><span><strong>{title(dataset.name)}</strong><small>{number(dataset.paragraphs)} paragraphs · {bytes(dataset.size_bytes)}</small></span><ChevronRight size={16}/></button>)}{!data.datasets.length && <div className="small-empty"><Database size={26}/><p>{connection === "loading" ? "Loading datasets…" : "Your collected text will appear here."}</p></div>}<button className="add-dataset" onClick={() => navigate("datasets")}><Plus size={15}/> Add a dataset</button></section></div>
          <section className="panel recent-activity"><div className="panel-heading"><h3>Recent activity</h3><button className="text-button" onClick={() => navigate("activity")}>View all <ArrowRight size={14}/></button></div>{data.jobs.length ? data.jobs.slice(0,3).map(jobRow) : <div className="activity-empty"><Terminal size={18}/><span>No activity yet.</span></div>}</section>
          
        </>}

        {screen === "datasets" && (viewerDataset ? <DatasetViewer key={viewerDataset.id} dataset={viewerDataset} onBack={() => setViewerId("")} onTrain={() => useDataset(viewerDataset.id)}/> : <>
          <PageHeading title="Datasets"><button className="secondary" disabled={!available} onClick={() => uploadRef.current?.click()}><Upload size={16}/>{busy === "upload" ? "Uploading…" : "Upload text"}</button><button className="primary" onClick={() => navigate("scraping")}><Plus size={17}/> Collect text</button></PageHeading>
          <input ref={uploadRef} type="file" accept=".txt,text/plain" className="hidden" aria-label="Upload text dataset" onChange={event => { const file = event.target.files?.[0]; if (file) void action("upload", async () => { const form = new FormData(); form.append("file", file); const dataset = await api<Dataset>("/datasets/upload", {method: "POST", body: form}); setDatasetId(dataset.id); setNotice("Text dataset uploaded"); }); event.target.value = ""; }}/>
          <section className="panel"><div className="panel-heading"><h3>Dataset library <span className="count-badge">{data.datasets.length}</span></h3><label className="dataset-sort"><span>Sort by</span><select value={datasetSort} onChange={event => setDatasetSort(event.target.value)}><option value="newest">Latest updated</option><option value="oldest">Oldest updated</option><option value="name">Name A–Z</option><option value="largest">Most words</option></select></label></div><div className="table-scroll"><table className="dataset-table"><thead><tr><th>Dataset</th><th>Type</th><th>Paragraphs</th><th>Words</th><th>Size</th><th>Updated</th><th><span className="sr-only">Actions</span></th></tr></thead><tbody>{sortedDatasets.map(dataset => <tr key={dataset.id}><td><button className="table-name" onClick={() => setPreviewId(dataset.id)}><span className="dataset-mini-icon"><Database size={18}/></span><span><strong>{title(dataset.name)}</strong><small>{Object.keys(dataset.topics).length} topics</small></span></button></td><td><span className={`type-badge ${dataset.kind}`}>{dataset.kind === "prepared" ? "Prepared" : dataset.kind === "raw" ? "Raw corpus" : "Uploaded"}</span></td><td>{number(dataset.paragraphs)}</td><td>{number(dataset.words)}</td><td>{bytes(dataset.size_bytes)}</td><td><time dateTime={new Date(dataset.modified_at * 1000).toISOString()}>{date(new Date(dataset.modified_at * 1000).toISOString())}</time></td><td><div className="dataset-actions"><button className="text-button" onClick={() => openDataset(dataset.id)}>View full dataset</button><button className="text-button" onClick={() => useDataset(dataset.id)}>Train <ArrowRight size={14}/></button></div></td></tr>)}</tbody></table></div>{!data.datasets.length && <EmptyState icon={Database} title={connection === "loading" ? "Loading your datasets…" : "Start with a collection of text."} description="Upload a UTF-8 text file or collect Myanmar articles from Wikipedia."/>}</section>
          <div className="info-strip"><FileText size={18}/><p><strong>Bring your own corpus.</strong> UTF-8 .txt, up to 25 MB. Separate paragraphs with blank lines.</p></div>
        </>)}

        {screen === "training" && <>
          <PageHeading title="Training"/>
          <TrainingSetup datasets={data.datasets} models={data.models} datasetId={datasetId} onDatasetChange={setDatasetId} settings={train} onSettingsChange={setTrain} available={!!available} running={!!activeTrain} submitting={busy === "train"} onStart={request => action("train", async () => { const endpoint = "model_id" in request && "dataset_id" in request ? "/train/finetune" : "/train"; const job = await post<Job>(endpoint, request); setTrainingJobId(job.id); setNotice("Training worker started"); })}/>
          {trainingMonitor}
        </>}

        {screen === "generate" && <>
          <PageHeading title="Generate">{selectedModel?.demo && <button className="secondary" onClick={() => {
            const demo = selectedModel.demo!;
            setGeneration({topic:demo.topic,prompt:demo.prompt,max_tokens:demo.max_tokens,temperature:demo.temperature,top_k:demo.top_k,seed:demo.seed});
            setGenerationJobId("");
          }}><Sparkles size={16}/> Load demo prompt</button>}</PageHeading>
          {!data.models.length && <div className="info-strip"><Layers3 size={22}/><p><strong>{connection === "loading" ? "Loading model library…" : "Your first model is waiting to be trained."}</strong> Complete a training run to generate text.</p><button className="secondary small" onClick={() => navigate("training")}>Set up training <ArrowRight size={14}/></button></div>}
          <div className="generate-grid"><form className="panel form-panel" onSubmit={event => { event.preventDefault(); void action("generate", async () => { const job = await post<Job>("/generate", {...generation, model_id: modelId}); setGenerationJobId(job.id); }); }}><div className="panel-heading"><h3>Prompt playground</h3><Sparkles size={18}/></div><div className="form-body"><Field label="Trained model"><select required value={modelId} onChange={e => setModelId(e.target.value)}><option value="" disabled>Select a saved model</option>{data.models.map(m => <option key={m.id} value={m.id}>{m.name} · v{m.revision || 1} · {m.steps} steps</option>)}</select></Field><div className="field"><span className="field-label" id="topic-label">Topic direction</span><div className="topic-pills" role="group" aria-labelledby="topic-label">{(data.topics.length ? data.topics : ["overview","history","geography","culture","people","economy","politics","nature","other"]).map(topic => <button type="button" key={topic} aria-pressed={generation.topic === topic} className={generation.topic === topic ? "chosen" : ""} onClick={() => setGeneration({...generation,topic})}>{title(topic)}</button>)}</div></div><Field label="Opening text"><textarea rows={5} maxLength={2000} value={generation.prompt} onChange={e => setGeneration({...generation,prompt:e.target.value})} placeholder="Give your model a few words to continue…"/></Field><div className="field-row"><NumberField label="Maximum new tokens" value={generation.max_tokens} min={1} max={512} onChange={value => setGeneration({...generation,max_tokens:value})}/><NumberField label="Temperature" value={generation.temperature} min={0.1} max={2} step={0.01} onChange={value => setGeneration({...generation,temperature:value})}/></div><div className="field-row"><NumberField label="Top-k sampling" value={generation.top_k} min={1} max={200} onChange={value => setGeneration({...generation,top_k:value})}/><NumberField label="Random seed" value={generation.seed} min={0} max={2147483647} onChange={value => setGeneration({...generation,seed:value})}/></div></div><div className="form-footer"><button className="primary" disabled={!available || !modelId || !!activeGenerate}>{activeGenerate || busy === "generate" ? <LoaderCircle size={16} className="spin"/> : <WandSparkles size={16}/>} Generate text</button></div></form>
          <section className="panel output-panel"><div className="panel-heading"><h3>Model output</h3><div className="output-actions"><button className="icon-button" aria-label="Copy generated text" disabled={!generationJob?.result.text} onClick={() => void action("copy", async () => { await navigator.clipboard.writeText(generationJob!.result.text!); setNotice("Generated text copied"); })}><Copy size={16}/></button><button className="icon-button" aria-label="Download generated text" disabled={!generationJob?.result.text} onClick={() => download(generationJob!.result.text!, "model-generated.txt")}><ArrowDownToLine size={17}/></button></div></div>{generationJob?.status === "completed" ? <div className="generated-content"><span className="pill">MODEL-GENERATED TEXT</span><p>{generationJob.result.text || "The model ended the sequence without producing text. Try another prompt or train for more steps."}</p><small>{generationJob.result.tokens} new tokens · {title(String(generationJob.config.topic))} · Seed {String(generationJob.config.seed)}</small></div> : generationJob && active(generationJob) ? <div className="output-empty"><LoaderCircle size={30} className="spin"/><h3>Finding the next words…</h3><p>{generationJob.message}</p><button className="text-button cancel" disabled={!!busy} onClick={() => void cancel(generationJob)}>Cancel generation</button></div> : generationJob?.status === "failed" ? <EmptyState icon={CircleHelp} title="Generation could not finish" description={generationJob.error || "Check the job logs and try again."}/> : generationJob?.status === "cancelled" ? <EmptyState icon={Square} title="Generation cancelled" description="Adjust your prompt and start a new generation."/> : <div className="output-empty"><div className="first-run-art"><Sparkles size={28}/></div><h3>Generated text</h3><code>&lt;topic:{generation.topic}&gt;</code></div>}<div className="output-note"><CircleHelp size={15}/><span>Experimental output may be inaccurate.</span></div></section></div>
          {selectedModel && <div className="model-summary"><Layers3 size={20}/><strong>{selectedModel.name}</strong><span>{number(selectedModel.parameters)} parameters</span><span>{selectedModel.steps} training steps</span><span>Validation loss {selectedModel.validation_loss}</span></div>}
        </>}

        {screen === "scraping" && <>
          <PageHeading title="Web scraping"/>
          <ScrapingForm presets={data.scrape_presets || []} available={!!available} running={!!activeScrape} submitting={busy === "scrape"} onStart={config => action("scrape", async () => { await post<Job>("/scrape", config); setNotice("Wikipedia collection started"); })}/>
          {activeScrape && <section className="panel collection-progress"><div className="panel-heading"><h3>{activeScrape.name}</h3><Status status={activeScrape.status}/></div><p>{activeScrape.message}</p><div className="progress-track"><div style={{width:`${activeScrape.progress*100}%`}}/></div><div className="monitor-footer"><span>{Math.round(activeScrape.progress*100)}% complete</span><button className="text-button cancel" disabled={!!busy} onClick={() => void cancel(activeScrape)}><Square size={12}/> Stop collection</button></div></section>}
          <section className="panel recent-activity"><div className="panel-heading"><h3>Collection history</h3></div>{data.jobs.filter(j => j.kind === "scrape").length ? data.jobs.filter(j => j.kind === "scrape").map(jobRow) : <div className="activity-empty"><Globe2 size={18}/><span>Your collection runs will appear here.</span></div>}</section>
        </>}

        {screen === "activity" && <><PageHeading title="Activity"/><section className="panel"><div className="panel-heading"><h3>Job history <span className="count-badge">{data.jobs.length}</span></h3><span className="subtle-label">{data.jobs.filter(active).length} ACTIVE</span></div>{data.jobs.length ? data.jobs.map(jobRow) : <EmptyState icon={Terminal} title="A fresh start." description="Training, scraping, and generation jobs will appear here."/>}</section></>}
      </div>
    </main>

    {previewDataset && <div className="modal-backdrop" onClick={() => setPreviewId("")}><section className="modal panel" role="dialog" aria-modal="true" aria-label="Dataset preview" onClick={event => event.stopPropagation()}><div className="panel-heading"><h3>{title(previewDataset.name)}</h3><button className="icon-button" aria-label="Close dataset preview" onClick={() => setPreviewId("")}><X size={19}/></button></div><div className="modal-body"><TopicBars dataset={previewDataset}/><h4>Sample paragraphs</h4>{previewDataset.sample.map((sample,index) => <div className="sample-paragraph" key={index}><span className="type-badge prepared">{title(sample.topic)}</span><p>{sample.text}</p></div>)}</div><div className="form-footer"><button className="text-button" onClick={() => openDataset(previewDataset.id)}>View full dataset <ArrowRight size={15}/></button><button className="primary" onClick={() => useDataset(previewDataset.id)}>Train with this dataset <ArrowRight size={16}/></button></div></section></div>}
    {logsId && <div className="modal-backdrop" onClick={() => setLogsId("")}><section className="modal log-modal panel" role="dialog" aria-modal="true" aria-label="Job logs" onClick={event => event.stopPropagation()}><div className="panel-heading"><h3><Terminal size={18}/> Worker logs</h3><button className="icon-button" aria-label="Close job logs" onClick={() => setLogsId("")}><X size={19}/></button></div><pre>{logs || "No log output yet. Worker output will appear here."}</pre><div className="form-footer"><span>Latest 24 KB · refreshed automatically</span><button className="secondary small" onClick={() => download(logs, `${logsId}.log`)}><ArrowDownToLine size={14}/> Download</button></div></section></div>}
  </div>;
}

function PageHeading({title,children}: {title: string; children?: React.ReactNode}) { return <div className="page-heading"><div><h1>{title}</h1></div><div className="heading-actions">{children}</div></div>; }
function Field({label,hint,children}: {label: string; hint?: string; children: React.ReactNode}) {
  const id = useId();
  return <div className="field"><label className="field-label" htmlFor={id}>{label}</label>{isValidElement(children) ? cloneElement(children as React.ReactElement<{id?: string; "aria-describedby"?: string}>, { id, "aria-describedby": hint ? `${id}-hint` : undefined }) : children}{hint && <span className="field-hint" id={`${id}-hint`}>{hint}</span>}</div>;
}
function NumberField({label,value,min,max,step,onChange}: {label: string; value: number; min: number; max: number; step?: number; onChange: (value: number) => void}) { return <Field label={label}><input type="number" required min={min} max={max} step={step || 1} value={value} onChange={e => onChange(Number(e.target.value))}/></Field>; }
function Status({status}: {status: string}) { return <span className={`status status-${status}`}><i/>{title(status)}</span>; }
function JobIcon({kind}: {kind: string}) { return kind === "train" ? <Activity size={18}/> : kind === "scrape" ? <Globe2 size={18}/> : <Sparkles size={18}/>; }
function Stat({label,value,icon: Icon}: {label: string; value: string; icon: typeof Database}) { return <section className="stat-card"><div><span>{label}</span><Icon size={17}/></div><strong>{value}</strong></section>; }
function EmptyState({icon: Icon,title,description}: {icon: typeof Database; title: string; description: string}) { return <div className="empty-state"><Icon size={28}/><h3>{title}</h3><p>{description}</p></div>; }
function TopicBars({dataset}: {dataset: Dataset}) { const topics = Object.entries(dataset.topics).sort((a,b) => b[1]-a[1]); const max = Math.max(1,...topics.map(([,n]) => n)); return <div className="topic-bars">{topics.map(([topic,count],index) => <div key={topic}><span>{title(topic)}</span><div><i style={{width:`${count/max*100}%`,opacity:1-index*.065}}/></div><small>{number(count)}</small></div>)}</div>; }
