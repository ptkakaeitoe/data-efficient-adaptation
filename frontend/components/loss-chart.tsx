"use client";

import { useId } from "react";
import type { Metric } from "@/lib/api";

export default function LossChart({ metrics }: { metrics: Metric[] }) {
  const gradient = useId().replace(/:/g, "");
  if (!metrics.length) return <div className="chart-empty"><div className="empty-axis" /><span>Loss metrics will appear as your model trains.</span></div>;
  const width = 640, height = 200, left = 43, top = 18, bottom = 30, right = 15;
  const losses = metrics.flatMap(point => [point.train_loss, point.validation_loss]);
  const min = Math.max(0, Math.min(...losses) - 0.4), max = Math.max(...losses) + 0.4;
  const minStep = metrics[0].step;
  const maxStep = Math.max(minStep + 1, metrics.at(-1)!.step);
  const x = (step: number) => left + ((step - minStep) / (maxStep - minStep)) * (width - left - right);
  const y = (loss: number) => top + ((max - loss) / (max - min)) * (height - top - bottom);
  const line = (key: "train_loss" | "validation_loss") => metrics.map((p, i) => `${i ? "L" : "M"}${x(p.step)},${y(p[key])}`).join(" ");
  const area = `${line("train_loss")} L${x(metrics.at(-1)!.step)},${height-bottom} L${left},${height-bottom} Z`;
  return <svg viewBox={`0 0 ${width} ${height}`} className="loss-chart" role="img" aria-label={`Training and validation loss over ${maxStep} steps. Latest training loss ${metrics.at(-1)!.train_loss}, validation loss ${metrics.at(-1)!.validation_loss}.`}>
    <defs><linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#187c62" stopOpacity=".12"/><stop offset="100%" stopColor="#187c62" stopOpacity="0"/></linearGradient></defs>
    {[0, .25, .5, .75, 1].map(t => { const yy = top + t * (height-top-bottom); return <g key={t}><line x1={left} y1={yy} x2={width-right} y2={yy} stroke="#e9edea" strokeDasharray="4 5"/><text x={left-10} y={yy+4} textAnchor="end">{(max-t*(max-min)).toFixed(1)}</text></g>; })}
    <path d={area} fill={`url(#${gradient})`}/>
    <path d={line("train_loss")} fill="none" stroke="#16775e" strokeWidth="2.5"/>
    <path d={line("validation_loss")} fill="none" stroke="#aa9470" strokeWidth="2" strokeDasharray="5 4"/>
    {metrics.map(p => <circle key={p.step} cx={x(p.step)} cy={y(p.train_loss)} r="3" fill="#16775e"><title>Step {p.step}: train {p.train_loss}, validation {p.validation_loss}</title></circle>)}
    <text x={left} y={height-6}>{minStep}</text><text x={width-right} y={height-6} textAnchor="end">Step {maxStep}</text>
  </svg>;
}
