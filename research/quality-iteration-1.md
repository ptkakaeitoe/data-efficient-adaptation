# Practical augmentation iteration 1

Development-only result, not a final test claim. One seed (17), original 40 validation items. Both conditions received exactly 262,144 input tokens from the same 40 original training parents, fixed model/revision, LoRA and optimization settings. Parent sequences matched for the shared prefix of 1,107 draws. No old test or fresh holdout evaluation was run.

- Repetition: 23/40 exact match (57.5%), macro token F1 73.71%.
- New-fact augmentation: 22/40 exact match (55.0%), macro token F1 69.57%.
- Augmentation minus repetition: -2.5 percentage points EM; -4.14 points F1. This pass did not improve validation performance.
- Training: 35.80s repetition, 37.25s augmentation; approximately 1.70GB peak MLX allocation each. Not total system RAM.

## Generation

Teacher generated questions about different answer spans in the same original training passages. Every accepted question passed exact span containment, answer-not-in-question, distinct question, distinct normalized answer, and a blind second answer from the same teacher. This is automatic correlated checking, not independent human verification.

157 attempted candidates yielded 18 accepted variants across 16/40 parents. Rejections: 120 repeated answers, 11 absent/leaked answers, 2 invalid answer lengths, and 6 blind-answer disagreements. Generation used 181 local teacher calls, 67.26s, 48,949 input tokens, and 5,356 output tokens. Nominal 50/50 treatment falls back to original when a parent lacks a variant; actual synthetic input exposure was 52,100/262,144 = 19.87%.

The two inherited session-only metadata counters in the new manifest were corrected to the actual generation ledger totals. Original and variant data bytes were not changed.

## Artifacts and entry points

- Dataset: artifacts/research/datasets/qa-36f72080802d/
- Frozen protocol: artifacts/research/protocols/exp-4806632d2eb0.json
- Comparison and attempt ledger: artifacts/research/quality/exp-4806632d2eb0/
- Run directories: artifacts/research/runs/exp-4806632d2eb0-{repetition,augmentation}-17/
- Engine: mlx_quality_v1; data_schema: new_fact_augmentation_v1.
- Loader: backend.research.quality.load_dataset.
- Runner: backend.research.quality_runner.run_condition.
- Each run retains adapters, validation predictions, metrics, sampling draws, and execution logs.
- All original study modules and artifacts remain unchanged by this work. No commits or remote operations performed.

## Verification

28 focused tests passed (quality audit, sampler, original protocol and model lock). Frozen protocol source hashes and dataset hashes revalidated after completion. Actual parent-draw prefix equality checked. No fresh holdout content was inspected.

## Possible next iteration, not launched

Preserve these results and frozen sources. A separate generator could keep the 18 accepted variants and fill missing slots using deterministic unused date or named-entity spans as answer anchors. Ask for a question targeting the supplied span without showing old questions, then retain all existing rejection and blind-answer checks. Register iteration 2 before validation. No claim that this will win is justified yet.

## Unrun experimental grid

backend/research/improvement.py, backend/research/runner_v2.py, scripts/research_improve.py, and tests/test_research_improvement.py contain an experimental four-strategy sampling/curriculum grid. It was superseded by the narrower quality iteration, never frozen, never trained, and has no results. Do not describe its candidates as tested.
