DATA-EFFICIENT ADAPTATION: REPRODUCIBILITY EVIDENCE

Main experiment: exp-6996d73ccece
Pilot: exp-264a771c707a
Dataset: qa-e873f9a0a191

The evidence archive contains source code, pinned dependency/model metadata,
frozen protocols, the finalized machine-labeled dataset, generation/filter logs,
per-run training logs, metrics and raw predictions. Large model weights, adapter
weights, virtual environments and temporary build files are excluded. The saved
adapters remain in artifacts/research/runs on the original Mac.

The original source articles were already collected before this experiment.
Each distributed QA record preserves its source URL, revision and license.
Follow the source's attribution/share-alike terms when redistributing passages.
The finalized task labels and paraphrases were generated locally and checked
with exact-span rules plus a separate pass of the SAME teacher model. They are
not human annotations or independent-model verification.

Observed main mean exact match on 80 held-out article questions:
- Limited repetition: 54.1667 percent.
- Limited augmentation: 48.7500 percent.
- Full-data reference: 61.2500 percent.
The augmentation-minus-repetition difference was -5.4167 percentage points;
the paired item-bootstrap 95 percent interval was [-11.25, 1.25] points.
It includes zero and does not incorporate population-wide or all seed uncertainty.
The unadapted baseline's exact match was zero, but it often included the answer
within explanatory prose. This is strict reference/format agreement, not a
human factual-correctness assessment. See the posthoc format diagnostic.

REPRODUCTION
1. Use the README instructions to create the Apple Silicon Python research
   environment. Exact observed package versions are in research/environment.txt.
2. Run scripts/research_setup.py to download the exact model revisions in
   research/models.json. Only publicly available, free weights are used.
3. Keep the archived protocol unchanged as evidence. Its paths refer to the
   original Mac. On a new machine, register a NEW protocol with the same model
   revisions, dataset, budget 262144, seeds 17,42,2026 and all other settings.
   New local paths/timestamps can change the protocol identifier.
4. Run scripts/research_suite.py --protocol NEW_PROTOCOL_ID. It rotates the
   three condition orders and uses a fresh process for each run. A normal
   scripts/research.py run also works, but timing then has a different scope.
5. Run scripts/analyze_research.py --protocol NEW_PROTOCOL_ID for complete-grid
   summaries, primary/secondary paired intervals and the posthoc diagnostic.

The dataset splits contain 160/40/80 original machine-generated QA examples,
one per article. Limited conditions use the same 40 originals; augmentation
adds 72 question paraphrases across 37 of these parents. No extra source facts
were added. All adapted runs process exactly 262144 input tokens, not equal
numbers of answer-supervised tokens or equal end-to-end compute. Training uses
packed 512-token blocks; boundaries can truncate examples and attention is not
reset between examples. Public pretraining overlap has not been ruled out.

Tracked preparation cost covers finalized QA construction, checking and variants
across sessions, not isolated augmentation cost or every earlier failed build.
The comparison is a small local exploratory study, not a universal ranking.
Hardware/timing are descriptive and subject to normal laptop system activity.

Integrity: research/model_checksums.json identifies model files; the main
protocol records runtime source hashes, and results/verification.json checks
those hashes, all expected runs and budgets. ZIP integrity is verified at build.

PRACTICAL FOLLOW-UP ITERATIONS
The first additional-question pass is exp-4806632d2eb0 on qa-36f72080802d.
It accepted 18 new-answer questions across 16 of the same 40 source passages.
The second, answer-anchored fill is exp-f23a4b3ade19 on qa-1144f4755f12.
It retained those 18 and added 44, giving 62 across 35 parents. Both compare
repetition and augmentation at 262144 input tokens, seed 17, on the original
40 validation questions only. Repetition scored 57.5 percent exact match; both
augmentation attempts scored 55.0 percent. Better coverage and lower second-pass
answer NLL do not establish a primary-score improvement. See quality-iteration
notes and research/results for every outcome and incremental/cumulative cost.

The new 160-article holdout qa-cfe914954025 was reserved before development and
remains UNEVALUATED. Its data are included only for traceability and future
properly frozen confirmation, not as reported evidence. The implemented
four-strategy sampling grid was never run and has no experimental results.

Final app verification: 72 Python tests, TypeScript and production build passed.
Live API/export checks passed. Full interactive browser QA remains incomplete.
