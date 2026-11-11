export type QA = { id: string; split: string; question: string; answer: string; context: string; title: string; topic: string; url: string; revision_id?: number; origin: string; review_status: string; parent_id?: string };
export type ResearchDataset = { data_schema?: string; id: string; name: string; created_at: string; counts: Record<string, number>; limited_articles: number; variants: number; label_origin: string; verification: string; audit: {article_overlap?: Record<string, number>; answer_containment?: boolean; train_only_variants?: boolean; same_parent_context_and_provenance?: boolean; limited_train_only?: boolean; new_answer_spans?: boolean; human_reviewed: number; limitations: string[]}; originals_sha256: string; variants_sha256: string };
export type Protocol = { id: string; registered_at: string; config_sha256: string; config: {name: string; dataset_id: string; token_budget: number; block_size: number; batch_size: number; rank: number; learning_rate: number; seeds: number[]; stage: string; primary_metric: string; checkpoint_rule: string; student: {repository: string; revision: string}; [key: string]: unknown} };
export type Scores = {n: number; exact_match: number; token_f1: number; answer_nll: number; answer_perplexity: number; seconds: number};
export type ResearchRun = {id: string; protocol_id: string; condition: string; seed: number; status: string; completed_at: string; stage: string; test?: Scores; validation?: Scores; processed_tokens: number; train_seconds: number; peak_memory_gb: number; trainable_parameters?: number};
export type ResearchJob = {id: string; kind: string; name: string; status: string; progress: number; message: string; error?: string; created_at: string; config: Record<string, unknown>; result: {text?: string; model?: string; model_label?: string; finish_reason?: string; dataset_id?: string; protocol_id?: string}; metrics: {step: number; train_loss: number; processed_tokens: number; elapsed_seconds: number}[]};
export type Summary = {condition: string; runs: number; seeds: number[]; exact_match: number; exact_match_sd: number | null; token_f1: number; token_f1_sd: number | null; train_seconds: number; peak_memory_gb: number; processed_tokens: number};
export type ResearchState = {question: string; datasets: ResearchDataset[]; protocols: Protocol[]; runs: ResearchRun[]; jobs: ResearchJob[]; models: Record<string, {repository: string; revision: string; path: string}>; runtime_ready: boolean; summary: Record<string, Summary[]>};
export type Prediction = {id: string; seed: number; question: string; answer: string; prediction: string; title: string; exact_match: number; token_f1: number};
export const conditionName = (value: string) => ({
  baseline: "Before extra training",
  repetition: "Repeat the same examples",
  augmentation: "Add AI-written questions",
  full_data: "Use all available examples",
}[value] || value);

export const stageName = (stage: string) => stage === "pilot" ? "Trial · validation only" : "Final test";
export const experimentLabel = (protocol: Protocol) => `${protocol.config.name} · ${stageName(protocol.config.stage)}`;
export const datasetLabel = (dataset: ResearchDataset) => `${dataset.name} · ${dataset.variants} ${dataset.data_schema === "new_fact_augmentation_v1" ? "new" : "rewritten"} questions`;
export const splitName = (split: string) => ({
  train: "All training examples", limited: "Small training subset", variants: "AI-written questions",
  validation: "Practice checks (validation)", test: "Final test questions",
}[split] || split);

export function preferredProtocol(state: ResearchState) {
  return state.protocols.find(p => p.config.stage === "main" && state.summary[p.id]?.length)
    || state.protocols.find(p => p.config.stage === "main")
    || state.protocols.find(p => state.runs.some(r => r.protocol_id === p.id))
    || state.protocols[0];
}
export function preferredDataset(state: ResearchState) {
  const main = preferredProtocol(state);
  return state.datasets.find(d => d.id === main?.config.dataset_id && d.data_schema !== "new_fact_augmentation_v1")
    || state.datasets.find(d => d.data_schema !== "new_fact_augmentation_v1")
    || state.datasets[0];
}
export function expectedEvaluations(protocol: Protocol) {
  const conditions = Array.isArray(protocol.config.conditions) ? protocol.config.conditions as string[] : ["repetition", "augmentation", "full_data"];
  const trained = conditions.flatMap(condition => protocol.config.seeds.map(seed => `${condition}:${seed}`));
  return protocol.config.engine === "mlx_quality_v1" ? trained : ["baseline:0", ...trained];
}
export function comparisonComplete(protocol: Protocol, runs: ResearchRun[]) {
  const completed = new Set(runs.filter(r => r.protocol_id === protocol.id && r.status === "completed").map(r => `${r.condition}:${r.seed}`));
  return expectedEvaluations(protocol).every(key => completed.has(key));
}
export function mainComparisonMessage(protocol: Protocol, runs: ResearchRun[], summary: Summary[]) {
  if (protocol.config.stage !== "main") return "Trial results use practice questions, not the final test. Do not treat them as final findings.";
  if (!comparisonComplete(protocol, runs)) return "This comparison is not complete yet. The scores show only the evaluations finished so far.";
  const repeat = summary.find(row => row.condition === "repetition");
  const extra = summary.find(row => row.condition === "augmentation");
  if (!repeat || !extra) return "Review the method scores below.";
  const difference = (repeat.exact_match - extra.exact_match) * 100;
  if (Math.abs(difference) < .05) return "The two limited-data methods have the same average answer-match score to one decimal place.";
  return `${difference > 0 ? "Repeating examples" : "Adding AI-written questions"} scored ${Math.abs(difference).toFixed(1)} percentage points higher on answer match in this test.`;
}
