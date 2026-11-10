"use client";

import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, ChevronLeft, ChevronRight, LoaderCircle, Search } from "lucide-react";
import { api, type Dataset, type DatasetPage } from "@/lib/api";

const title = (value: string) => value.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
const count = (value: number) => value.toLocaleString();

export default function DatasetViewer({ dataset, onBack, onTrain }: {
  dataset: Dataset; onBack: () => void; onTrain: () => void;
}) {
  const [page, setPage] = useState<DatasetPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [limit, setLimit] = useState(25);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [topic, setTopic] = useState("");
  const [split, setSplit] = useState("all");
  const [jump, setJump] = useState("1");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError("");
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit), q: query, topic, split });
    api<DatasetPage>(`/datasets/${encodeURIComponent(dataset.id)}/records?${params}`, { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setPage(result); })
      .catch(reason => { if (!controller.signal.aborted) setError((reason as Error).message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [dataset.id, offset, limit, query, topic, split, retry]);

  useEffect(() => { setJump(String(Math.floor(offset / limit) + 1)); }, [offset, limit]);
  const pages = Math.max(1, Math.ceil((page?.total || 0) / limit));
  const current = Math.floor(offset / limit) + 1;
  const first = page?.total ? offset + 1 : 0;
  const last = Math.min(offset + limit, page?.total || 0);
  const pagination = <div className="dataset-pagination">
    <span>{page ? `${count(first)}–${count(last)} of ${count(page.total)} records` : "Loading records…"}</span>
    <div><button className="secondary small" aria-label="Previous dataset page" disabled={loading || offset === 0 || !!error} onClick={() => setOffset(Math.max(0, offset-limit))}><ChevronLeft size={15}/> Previous</button>
      <form className="page-jump" onSubmit={event => { event.preventDefault(); setOffset((Number(jump)-1)*limit); }}><label htmlFor="dataset-page">Page</label><input id="dataset-page" type="number" min={1} max={pages} required value={jump} disabled={loading || !!error} onChange={event => setJump(event.target.value)}/><span>of {count(pages)}</span><button className="text-button" disabled={loading || !!error}>Go</button></form>
      <button className="secondary small" aria-label="Next dataset page" disabled={loading || !!error || !page || offset+limit >= page.total} onClick={() => setOffset(offset+limit)}>Next <ChevronRight size={15}/></button></div>
  </div>;

  return <section className="dataset-viewer">
    <button className="text-button viewer-back" onClick={onBack}><ArrowLeft size={16}/> Back to datasets</button>
    <div className="page-heading"><h1>{title(dataset.name)}</h1><button className="primary" onClick={onTrain}>Train with this dataset <ArrowRight size={16}/></button></div>
    <div className="dataset-viewer-controls">
      <form className="dataset-search" onSubmit={event => { event.preventDefault(); setOffset(0); setQuery(search.trim()); }}><label className="sr-only" htmlFor="dataset-search">Search dataset</label><input id="dataset-search" type="search" maxLength={200} placeholder="Search text or article title" value={search} onChange={event => setSearch(event.target.value)}/><button className="secondary" aria-label="Search dataset"><Search size={16}/> Search</button></form>
      <div className="viewer-filter"><label htmlFor="dataset-topic">Topic</label><select id="dataset-topic" value={topic} onChange={event => { setTopic(event.target.value); setOffset(0); }}><option value="">All topics</option>{Object.keys(dataset.topics).sort().map(value => <option key={value} value={value}>{title(value)}</option>)}</select></div>
      {dataset.kind === "prepared" && <div className="viewer-filter"><label htmlFor="dataset-split">Split</label><select id="dataset-split" value={split} onChange={event => { setSplit(event.target.value); setOffset(0); }}><option value="all">All splits</option>{(page?.available_splits || []).map(value => <option key={value} value={value}>{title(value)}</option>)}</select></div>}
      <div className="viewer-filter"><label htmlFor="dataset-limit">Per page</label><select id="dataset-limit" value={limit} onChange={event => { setLimit(Number(event.target.value)); setOffset(0); }}>{[25,50,100].map(value => <option key={value} value={value}>{value}</option>)}</select></div>
    </div>
    {(query || topic || split !== "all") && <button className="text-button" onClick={() => { setSearch(""); setQuery(""); setTopic(""); setSplit("all"); setOffset(0); }}>Clear filters</button>}
    {error && <div className="error-banner" role="alert"><span>{error}</span><button className="secondary small" onClick={() => setRetry(retry+1)}>Retry</button></div>}
    {pagination}
    <div className="dataset-records" aria-busy={loading}>
      {loading ? <div className="viewer-loading" role="status"><LoaderCircle size={20} className="spin"/> Loading records…</div> : !error && !page?.items.length ? <div className="viewer-loading">No matching records.</div> : !error && page?.items.map(item => {
        const {text, ...metadata} = item.data;
        return <article className="dataset-record" key={`${item.split}-${item.number}`}>
          <header><strong>{item.data.title || `Record ${count(item.number)}`}</strong><div><span>{title(item.data.topic)}</span>{item.split !== "corpus" && <span>{title(item.split)}</span>}<span>#{count(item.number)}</span></div></header>
          {item.data.section && <span className="record-section">{item.data.section}</span>}
          <p>{text}</p>
          <div className="record-footer">{item.data.url && /^https?:\/\//.test(item.data.url) && <a href={item.data.url} target="_blank" rel="noreferrer">Source <ArrowRight size={13}/></a>}<details><summary>Metadata</summary><pre>{JSON.stringify(metadata, null, 2)}</pre></details></div>
        </article>;
      })}
    </div>
    {!loading && !error && page && page.total > limit && <button className="text-button" onClick={() => window.scrollTo({top:0,behavior:"smooth"})}>Back to page controls ↑ · Page {current}</button>}
  </section>;
}
