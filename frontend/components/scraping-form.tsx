"use client";

import { useEffect, useId, useState } from "react";
import { Check, ChevronDown, Globe2, LoaderCircle, Settings2 } from "lucide-react";
import type { ScrapePreset } from "@/lib/api";

type Settings = Omit<ScrapePreset["settings"], "pages"> & { pages: string; user_agent: string };
type Request = ScrapePreset["settings"] & { user_agent: string; preset_id?: string };

export default function ScrapingForm({ presets, available, running, submitting, onStart }: {
  presets: ScrapePreset[]; available: boolean; running: boolean; submitting: boolean;
  onStart: (request: Request) => Promise<void>;
}) {
  const [selected, setSelected] = useState("essentials");
  const [customize, setCustomize] = useState(false);
  const [settings, setSettings] = useState<Settings | null>(null);
  const id = useId();

  useEffect(() => {
    if (!settings && presets.length) {
      const initial = presets.find(preset => preset.id === "essentials") || presets[0];
      setSelected(initial.id);
      setSettings({ ...initial.settings, pages: initial.settings.pages.join("\n"), user_agent: "" });
    }
  }, [presets, settings]);

  function choose(preset: ScrapePreset) {
    setSelected(preset.id);
    setSettings({ ...preset.settings, pages: preset.settings.pages.join("\n"), user_agent: settings?.user_agent || "" });
    setCustomize(false);
  }

  function update(patch: Partial<Settings>) {
    if (settings) { setSettings({ ...settings, ...patch }); setSelected("custom"); }
  }

  const numeric = (label: string, key: "max_pages" | "min_words" | "delay_seconds" | "category_depth", min: number, max: number, step=1) => <label className="field">
    <span className="field-label">{label}</span><input type="number" required min={min} max={max} step={step} value={settings![key]} onChange={event => update({ [key]: Number(event.target.value) })}/>
  </label>;

  return <form className="scraping-form" onSubmit={event => {
    event.preventDefault();
    if (!settings) return;
    void onStart({ ...settings, pages: settings.pages.split("\n").map(page => page.trim()).filter(Boolean),
      ...(selected === "custom" ? {} : { preset_id: selected }) });
  }}>
    <div className="panel-heading"><h3>Choose a collection</h3><span className="source-badge"><Globe2 size={14}/> WIKIPEDIA</span></div>
    <div className="scrape-presets" role="group" aria-label="Scraping presets">
      {presets.map(preset => <button type="button" key={preset.id} className="preset-option" aria-pressed={selected === preset.id} onClick={() => choose(preset)}>
        <span><strong>{preset.label}</strong><small>{preset.description}</small></span><Check size={17} className={selected === preset.id ? "" : "invisible"}/>
      </button>)}
      <button type="button" className="preset-option" aria-pressed={selected === "custom"} disabled={!settings} onClick={() => {
        if (settings && selected !== "custom") setSettings({...settings, name: "", pages: "", mode: "pages"});
        setSelected("custom"); setCustomize(true);
      }}><span><strong>Custom collection</strong><small>Your own titles or categories</small></span><Settings2 size={17}/></button>
    </div>
    {!settings ? <p className="preset-loading">Loading presets…</p> : <>
      <button className="advanced-toggle" type="button" aria-expanded={customize} aria-controls={`${id}-settings`} onClick={() => setCustomize(!customize)}><Settings2 size={16}/> Customize settings <ChevronDown size={15} className={customize ? "rotate" : ""}/></button>
      {customize && <div className="scrape-custom-settings" id={`${id}-settings`}>
        <label className="field"><span className="field-label">Dataset name</span><input required placeholder="e.g. thailand-history" pattern="[a-zA-Z0-9][a-zA-Z0-9_-]{0,49}" maxLength={50} value={settings.name} onChange={event => update({name: event.target.value})}/></label>
        <div className="field"><label className="field-label" htmlFor={`${id}-method`}>Collection method</label><select id={`${id}-method`} value={settings.mode} onChange={event => update({mode: event.target.value as Settings["mode"], pages: settings.pages.split("\n").map(page => {
          const title = page.trim().replace(/^Category:/i, "");
          return title && event.target.value === "categories" ? `Category:${title}` : title;
        }).join("\n")})}><option value="pages">Specific articles</option><option value="categories">Category discovery</option></select></div>
        <label className="field"><span className="field-label">{settings.mode === "pages" ? "Article titles" : "Category names"}</span><textarea required rows={5} maxLength={20000} value={settings.pages} onChange={event => update({pages: event.target.value})}/><span className="field-hint">One {settings.mode === "pages" ? "title" : "Category: name"} per line.</span></label>
        <div className="field-row">{numeric("Maximum articles", "max_pages", 1, 1000)}{numeric("Minimum paragraph words", "min_words", 10, 500)}</div>
        <div className="field-row">{numeric("Request delay (seconds)", "delay_seconds", 0.2, 10, 0.1)}{settings.mode === "categories" && numeric("Category depth", "category_depth", 0, 2)}</div>
        <label className="field"><span className="field-label">User agent (optional)</span><input minLength={10} maxLength={300} placeholder="MyProject/0.1 (contact: your@email.com)" value={settings.user_agent} onChange={event => setSettings({...settings,user_agent:event.target.value})}/><span className="field-hint">Uses WIKIMEDIA_USER_AGENT or the app default.</span></label>
      </div>}
    </>}
    <div className="form-footer"><span>{running ? "A collection is already running" : settings?.name ? `Dataset: ${settings.name}` : "Saves a new dataset"}</span><button className="primary" disabled={!available || running || !settings}>{submitting ? <LoaderCircle size={16} className="spin"/> : <Globe2 size={16}/>} Start scraping</button></div>
  </form>;
}
