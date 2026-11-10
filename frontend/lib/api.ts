export type Dataset = {
  id: string; name: string; kind: "prepared" | "raw" | "uploaded";
  paragraphs: number; words: number; size_bytes: number; modified_at: number;
  topics: Record<string, number>; sample: { text: string; topic: string }[];
};
export type Metric = { step: number; train_loss: number; validation_loss: number; elapsed_seconds: number };
export type DatasetPage = {
  dataset_id: string; total: number; offset: number; limit: number; available_splits: string[];
  items: { number: number; split: string;
    data: { text: string; topic: string; title?: string; section?: string; url?: string; [key: string]: unknown } }[];
};
export type Job = {
  id: string; kind: "train" | "scrape" | "generate"; name: string;
  status: string; progress: number; message: string; error: string | null;
  created_at: string; metrics: Metric[]; config: Record<string, unknown>;
  result: { text?: string; tokens?: number; dataset_id?: string; model_id?: string; errors?: {title: string; error: string}[] };
};
export type TrainingSettings = {
  name: string; steps: number; batch_size: number; block_size: number; embedding_dim: number;
  layers: number; heads: number; learning_rate: number; vocab_size: number;
  eval_interval: number; seed: number; device: string;
};
export type Model = {
  id: string; name: string; dataset_id: string; parameters: number; steps: number;
  validation_loss: number; perplexity: number; created_at: string; device: string;
  architecture: { layers: number; heads: number; embedding_dim: number; block_size: number; vocab_size: number };
  training_config?: TrainingSettings & { dataset_id: string; model_id?: string | null };
  revision?: number; parent_model_id?: string | null; run_steps?: number; start_step?: number;
  checkpoint_step?: number; training_kind?: string; train_tokens?: number; validation_tokens?: number;
  demo?: { recommended?: boolean; topic: string; prompt: string; max_tokens: number;
    temperature: number; top_k: number; seed: number; description?: string };
};
export type ScrapePreset = {
  id: string; label: string; description: string;
  settings: { name: string; mode: "pages" | "categories"; pages: string[];
    max_pages: number; min_words: number; delay_seconds: number; category_depth: number };
};
export type Overview = { datasets: Dataset[]; jobs: Job[]; models: Model[]; topics: string[]; scrape_presets?: ScrapePreset[] };

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { cache: "no-store", ...options });
  } catch {
    throw new Error("Cannot reach the backend. Start FastAPI on port 8000 and try again.");
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    let message = payload?.detail;
    if (Array.isArray(message)) message = message.map((item: {msg: string; loc: string[]}) => `${item.loc.slice(1).join(".")}: ${item.msg}`).join(" · ");
    throw new Error(typeof message === "string" ? message : `Backend request failed (${response.status}). Check that FastAPI is running.`);
  }
  return response.json();
}

export function post<T>(path: string, body: unknown): Promise<T> {
  return api<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}
