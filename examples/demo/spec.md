# Three holdouts on a public geochemical survey

> Demo paper for claimforge. Every number below is a slot bound to `results/experiment.csv`.

## Abstract

On {{experiment.n_samples}} stream-sediment samples, random cross-validation reports AUC
{{experiment.auc_random:.3f}} while grouped folds on {{experiment.block_degrees:.1f}}-degree blocks
report {{experiment.auc_blocked:.3f}}. Withholding every sample within 25 km of a known deposit
drops top-10% capture from {{experiment.capture_in_region:.1%}} to
{{experiment.capture_unseen:.1%}}. The gap is 0.040 AUC points.

## Method

One model, one feature set, three evaluations. The blocked score on
{{experiment.block_degrees:.1f}}-degree blocks is the headline; the random score is reported beside
it so a reader can see what the split is worth.
