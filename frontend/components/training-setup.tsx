"use client";

import { cloneElement, isValidElement, useEffect, useId, useState } from "react";
import { ChevronDown, Database, Layers3, LoaderCircle, LockKeyhole, Play, Plus, Settings2 } from "lucide-react";
import type { Dataset, Model, TrainingSettings } from "@/lib/api";

const title = (value: string) => value.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
const count = (value: number) => value.toLocaleString();

export default function TrainingSetup({ datasets, models, datasetId, onDatasetChange, settings, onSettingsChange, available, running, submitting, onStart }: {
  datasets: Dataset[]; models: Model[]; datasetId: string; onDatasetChange: (id: string) => void;
  settings: TrainingSettings; onSettingsChange: (settings: TrainingSettings) => void;
  available: boolean; running: boolean; submitting: boolean;
  onStart: (request: (TrainingSettings & {dataset_id: string}) | {model_id: string} | {model_id: string; dataset_id: string; steps: number; eval_interval: number}) => Promise<void>;
}) {
  const [mode, setMode] = useState<"new" | "existing">("new");
  const [previousId, setPreviousId] = useState("");
  const [advanced, setAdvanced] = useState(false);
  const [existingDatasetId, setExistingDatasetId] = useState("");
  const previous = models.find(model => model.id === previousId);
  const targetDatasetId = existingDatasetId || previous?.dataset_id;
  const newDataset = !!previous && !!existingDatasetId && existingDatasetId !== previous.dataset_id;
  const dataset = datasets.find(item => item.id === (mode === "existing" ? targetDatasetId : datasetId));
  const config = mode === "existing" ? previous?.training_config : settings;

  useEffect(() => { if (!previousId && models.length) setPreviousId(models[0].id); }, [models, previousId]);
  function change(patch: Partial<TrainingSettings>) { onSettingsChange({...settings,...patch}); }
  const numeric = (label: string, key: "steps" | "batch_size" | "layers" | "learning_rate" | "vocab_size" | "eval_interval" | "seed", min: number, max: number, step=1) => <Field label={label}><input required type="number" min={min} max={max} step={step} value={settings[key]} onChange={event => change({[key]:Number(event.target.value)})}/></Field>;

  return <>
    <div className="training-mode" role="group" aria-label="Training mode"><button type="button" aria-pressed={mode === "new"} onClick={() => setMode("new")}><Plus size={17}/> New model</button><button type="button" aria-pressed={mode === "existing"} onClick={() => setMode("existing")}><Layers3 size={17}/> Continue existing model</button></div>
    <div className="form-grid"><form className="panel form-panel" onSubmit={event => {
      event.preventDefault();
      if (mode === "existing") {
        if (previous?.training_config) void onStart(newDataset ? {model_id: previous.id, dataset_id: existingDatasetId, steps: previous.training_config.steps, eval_interval: previous.training_config.eval_interval} : {model_id: previous.id});
      }
      else void onStart({...settings,dataset_id:datasetId});
    }}>
      <div className="panel-heading"><h3>{mode === "new" ? "New model" : "Continue training"}</h3>{mode === "existing" && <LockKeyhole size={16}/>}</div>
      <div className="form-body">{mode === "new" ? <>
        <Field label="Model name"><input required maxLength={80} value={settings.name} onChange={event => change({name:event.target.value})}/></Field>
        <Field label="Training dataset"><select required value={datasetId} onChange={event => onDatasetChange(event.target.value)}><option value="" disabled>Select a text dataset</option>{datasets.map(item => <option key={item.id} value={item.id}>{title(item.name)} · {item.kind}</option>)}</select></Field>
        {numeric("Training steps","steps",1,100000)}
        <button className="advanced-toggle" type="button" aria-expanded={advanced} onClick={() => setAdvanced(!advanced)}><Settings2 size={16}/> Model settings <ChevronDown size={15} className={advanced ? "rotate" : ""}/></button>
        {advanced && <div className="advanced-fields">
          <div className="field-row">{numeric("Batch size","batch_size",1,64)}<Field label="Context length"><select value={settings.block_size} onChange={event => change({block_size:Number(event.target.value)})}>{[32,64,128,256].map(value => <option key={value} value={value}>{value} tokens</option>)}</select></Field></div>
          <div className="field-row"><Field label="Embedding dimension"><select value={settings.embedding_dim} onChange={event => change({embedding_dim:Number(event.target.value)})}>{[64,128,256].map(value => <option key={value} value={value}>{value}</option>)}</select></Field>{numeric("Transformer layers","layers",1,6)}</div>
          <div className="field-row"><Field label="Attention heads"><select value={settings.heads} onChange={event => change({heads:Number(event.target.value)})}>{[2,4,8].map(value => <option key={value}>{value}</option>)}</select></Field>{numeric("Vocabulary size","vocab_size",512,16000)}</div>
          <div className="field-row">{numeric("Learning rate","learning_rate",0.000001,0.01,0.000001)}{numeric("Evaluate every (steps)","eval_interval",1,1000)}</div>
          <div className="field-row">{numeric("Random seed","seed",0,2147483647)}<Field label="Device"><select value={settings.device} onChange={event => change({device:event.target.value})}><option value="auto">Auto · CUDA or CPU</option><option value="cpu">CPU</option><option value="mps">Apple Silicon · MPS</option><option value="cuda">NVIDIA · CUDA</option></select></Field></div>
        </div>}
      </> : <>
        <Field label="Saved model"><select required value={previousId} onChange={event => {setPreviousId(event.target.value); setExistingDatasetId("");}}><option value="" disabled>Select a previous model</option>{models.map(model => <option key={model.id} value={model.id}>{model.name} · v{model.revision || 1} · {count(model.steps)} steps · {model.id.slice(0,8)}</option>)}</select></Field>
        {previous && <Field label="Training dataset"><select value={existingDatasetId} onChange={event => setExistingDatasetId(event.target.value)}><option value="">Original dataset · reuse saved data</option>{datasets.filter(item => item.id !== previous.dataset_id).map(item => <option key={item.id} value={item.id}>{title(item.name)} · {item.kind}</option>)}</select></Field>}
        {newDataset && <p className="training-note">Train on the selected dataset using the saved weights and tokenizer.</p>}
        {!models.length && <p className="training-note">Train a new model first.</p>}
        {previous && <div className="saved-settings">
          <p className="training-note"><LockKeyhole size={15}/> Saved settings are reused automatically.</p>
          <dl><div><dt>Dataset</dt><dd>{dataset ? title(dataset.name) : previous.dataset_id}</dd></div><div><dt>Completed steps</dt><dd>{count(previous.steps)}</dd></div><div><dt>Additional steps</dt><dd>{config?.steps ? count(config.steps) : "—"}</dd></div><div><dt>Batch size</dt><dd>{config?.batch_size ?? "—"}</dd></div><div><dt>Learning rate</dt><dd>{config?.learning_rate ?? "—"}</dd></div><div><dt>Device</dt><dd>{title(config?.device || previous.device)}</dd></div><div><dt>Vocabulary</dt><dd>{count(previous.architecture.vocab_size)} tokens</dd></div><div><dt>Validation loss</dt><dd>{previous.validation_loss}</dd></div></dl>
        </div>}
      </>}</div>
      <div className="form-footer"><span>{running ? "A training run is already active" : mode === "existing" ? "Saves a new model revision" : "Trains from scratch"}</span><button className="primary" disabled={!available || running || (mode === "existing" ? !previous?.training_config : !datasetId)}>{submitting ? <LoaderCircle size={16} className="spin"/> : <Play size={15}/>} {mode === "existing" ? "Continue training" : "Create & train model"}</button></div>
    </form>
    <aside className="form-aside">
      <section className="architecture-card"><h3>{mode === "existing" ? "Saved model" : "Model configuration"}</h3><div><span>Architecture</span><strong>Decoder-only Transformer</strong></div><div><span>Layers / attention heads</span><strong>{mode === "existing" ? previous ? `${previous.architecture.layers} / ${previous.architecture.heads}` : "—" : `${settings.layers} / ${settings.heads}`}</strong></div><div><span>Embedding dimension</span><strong>{mode === "existing" ? previous?.architecture.embedding_dim ?? "—" : settings.embedding_dim}</strong></div><div><span>Context length</span><strong>{mode === "existing" ? previous?.architecture.block_size ?? "—" : settings.block_size} tokens</strong></div><div><span>Tokenizer</span><strong>{mode === "existing" ? "Reuse saved tokenizer" : "New byte-level BPE"}</strong></div></section>
      {dataset && <section className="panel dataset-detail"><div className="panel-heading"><h3>{title(dataset.name)}</h3><Database size={18}/></div><div className="detail-stats"><div><strong>{count(dataset.paragraphs)}</strong><span>Paragraphs</span></div><div><strong>{count(dataset.words)}</strong><span>Words</span></div></div></section>}
    </aside></div>
  </>;
}

function Field({label,children}: {label: string; children: React.ReactNode}) {
  const id = useId();
  return <div className="field"><label className="field-label" htmlFor={id}>{label}</label>{isValidElement(children) ? cloneElement(children as React.ReactElement<{id?: string}>, {id}) : children}</div>;
}
