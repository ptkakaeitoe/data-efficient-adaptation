# Practical augmentation iteration 2: answer-anchored fill

This was the final authorized focused iteration. No further iteration or holdout evaluation was launched. It improved generation coverage but did not improve the primary validation result.

## Results: seed 17, original 40 validation items

- Repetition: 23/40 exact match (57.5%); macro token F1 73.71%; answer NLL 0.4574.
- Answer-anchored augmentation: 22/40 exact match (55.0%); macro token F1 69.36%; answer NLL 0.4265.
- Difference: -2.5 percentage points exact match, -4.36 points F1. Lower NLL does not override the lower primary exact-match score.
- Iteration1 augmentation had also scored 22/40, with F1 69.57%. Neither iteration beat matched repetition.
- One seed and 40 development items are insufficient for a general superiority or significance claim. No test results were produced by either iteration.

Both conditions used 262,144 input tokens, the same 40 original training parents, fixed student model and revision, rank 8/scale 16 LoRA, learning rate 1e-4,512-token blocks, batch 2, answer-only loss, and final-budget checkpoints. The actual parent sequence matched for the shared prefix of 1,102 draws. Repetition's token stream was identical to iteration 1 and reproduced its validation EM/F1 exactly. Augmentation training took 36.61 s with approximately 1.70 GB peak MLX allocated memory, not total system RAM.

## Generation refinement and costs

A new generator selected deterministic exact date/name spans from the same 40 training passages. Candidate spans were filtered against original and accepted answers using bidirectional normalized substring overlap. Dates were prioritized, followed by heuristic multiword and single-word name candidates, using a fixed seed 17 hash order within each category. At most 4 anchors per parent were attempted until 2 total variants were accepted.

The teacher received the passage and required answer span, never the old questions. Accepted questions required an exact source answer, no answer leakage in the question, unique question text, and a blind same-teacher answer match. Heuristic names are candidate spans rather than proven entities. Same-teacher checking remains correlated and is not human verification.

- Preserved all 18 accepted iteration 1 variants byte-for-byte.
- Added 44 accepted variants, total 62 across 35/40 parents (up from 16/40).
- 99 candidate attempts; 38 rejected for blind-answer disagreement and 17 for absent/leaked answers.
- Additional 181 teacher calls,37.74s,44,315 input tokens,1,961 output tokens.
- Cumulative generation across both passes: 362 calls,105.00s,93,264 input tokens,7,317 output tokens.
- Actual synthetic input exposure: 116,478/262,144 =44.43%. Uncovered parents still fell back to originals under the fixed parent-balanced 50/50 sampler.
- Answer-supervised training tokens: 7,434 for augmentation versus 8,165 for repetition; input-token budgets, not answer-token budgets, were equal.

## Artifacts

- Generator: backend/research/quality_anchors.py.
- Tests: tests/test_research_quality_anchors.py.
- Dataset and all anchor plans, prompts, candidate outputs, rejections, blind checks and generation costs: artifacts/research/datasets/qa-1144f4755f12/.
- Frozen protocol: artifacts/research/protocols/exp-f23a4b3ade19.json.
- Comparison and attempt ledger: artifacts/research/quality/exp-f23a4b3ade19/.
- Runs: artifacts/research/runs/exp-f23a4b3ade19-{repetition,augmentation}-17/.
- Combined execution log: research/quality-iteration-2.log.
- Iteration1 summary: research/quality-iteration-1.md.

The app-compatible engine remains mlx_quality_v1, data_schema new_fact_augmentation_v1. The protocol explicitly records quality_iteration 2, generation_strategy answer_anchored_fill_v2, its generator source hash and parent protocol. Loader and runner remain backend.research.quality.load_dataset and backend.research.quality_runner.run_condition.

## Verification

30 focused tests passed. Both frozen quality protocols and both datasets revalidated after completion. Verified identical repetition streams, actual parent prefix equality, all 18 inherited variants as an unchanged byte prefix, and the exact new generator source hash. Original study core files remain unchanged; v1 quality runtime files also remain unchanged. Four-strategy experimental grid remains unrun. Fresh holdout was not inspected. No commit, push, external download or paid tool was used.
