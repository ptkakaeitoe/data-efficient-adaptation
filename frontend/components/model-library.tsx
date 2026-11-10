"use client";

import { useState } from "react";
import { ArrowRight, Layers3 } from "lucide-react";
import type { Dataset, Job, Model } from "@/lib/api";
import LossChart from "./loss-chart";

const count = (value?: number) => value == null ? "—" : value.toLocaleString("en");

export default function ModelLibrary({models,datasets,jobs,loading,onGenerate}: {
  models: Model[]; datasets: Dataset[]; jobs: Job[]; loading: boolean; onGenerate: (id: string) => void;
}) {
  const [selectedId,setSelectedId] = useState("");
  const model = models.find(item => item.id === selectedId) || models[0];
  const parent = models.find(item => item.id === model?.parent_model_id);
  const job = jobs.find(item => item.kind === "train" && item.result.model_id === model?.id);
  const datasetName = datasets.find(item => item.id === model?.dataset_id)?.name || model?.dataset_id;
  const rows = (values: [string, string | number | undefined][]) => <dl className="model-properties">{values.map(([label,value]) => <div key={label}><dt>{label}</dt><dd>{value ?? "—"}</dd></div>)}</dl>;

  return <>
    <div className="page-heading"><h1>Models</h1><span className="count-badge">{models.length} saved</span></div>
    {!model ? <div className="small-empty"><Layers3 size={28}/><p>{loading ? "Loading models…" : "Your completed training runs will appear here."}</p></div> : <div className="model-library">
      <nav className="model-list" aria-label="Saved models">{models.map(item => <button key={item.id} className={`model-list-item ${model.id === item.id ? "selected" : ""}`} aria-pressed={model.id === item.id} onClick={() => setSelectedId(item.id)}><span><strong>{item.name}</strong><small>v{item.revision || 1} · {count(item.steps)} steps</small></span><ArrowRight size={16}/></button>)}</nav>
      <section className="model-inspector" aria-label="Model details">
        <header className="model-inspector-heading"><div><h2>{model.name}</h2><span>Version {model.revision || 1} · {new Date(model.created_at).toLocaleString()}</span></div><button className="primary" onClick={() => onGenerate(model.id)}>Generate <ArrowRight size={16}/></button></header>
        <div className="model-key-stats">{[["Parameters",count(model.parameters)],["Training steps",count(model.steps)],["Validation loss",model.validation_loss?.toFixed(4) ?? "—"],["Perplexity",model.perplexity?.toFixed(2) ?? "—"]].map(([label,value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
        <div className="model-detail-columns">
          <section><h3>Architecture</h3>{rows([["Layers",model.architecture.layers],["Attention heads",model.architecture.heads],["Embedding dimension",model.architecture.embedding_dim],["Context length",`${model.architecture.block_size} tokens`],["Vocabulary",count(model.architecture.vocab_size)]])}</section>
          <section><h3>Training</h3>{rows([["Dataset",datasetName],["Device",model.device],["Steps in this run",count(model.run_steps ?? model.steps)],["Saved checkpoint step",count(model.checkpoint_step)],["Batch size",model.training_config?.batch_size],["Learning rate",model.training_config?.learning_rate],["Random seed",model.training_config?.seed],["Training tokens",count(model.train_tokens)],["Validation tokens",count(model.validation_tokens)]])}</section>
        </div>
        {model.parent_model_id && <div className="model-lineage"><span>Continued from</span>{parent ? <button className="text-button" onClick={() => setSelectedId(parent.id)}>{parent.name} · v{parent.revision || 1} <ArrowRight size={14}/></button> : <code>{model.parent_model_id}</code>}</div>}
        {job?.metrics.length ? <section className="model-loss"><h3>Training loss</h3><div className="chart-legend"><span><i/>Training</span><span><i className="validation"/>Validation</span></div><LossChart metrics={job.metrics}/></section> : null}
        <div className="model-identifier">Model ID <code>{model.id}</code></div>
      </section>
    </div>}
  </>;
}
