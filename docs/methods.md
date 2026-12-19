# From source alerts to routing decisions

This page describes the historical experiment. The [independent demonstration model](demo-model.md) uses different training inputs, targets, preprocessing and forest settings.

## Unit and eligibility

The [DataRobot sample](../data/README.md) contains one existing synthetic alert per row. All 10,000 rows have ALERT equal to 1 and a binary SAR disposition, including 1,026 positives. All qualified, with no row removal. There is no explicit time, customer or alert identifier. The study used file identity and row position for exact joins. It cannot establish customer independence, chronological validity or availability of each feature at alert time.

[Cleaning](../src/trueflag/datarobot_cleaning.py) encodes 200 empty incomes and 4,903 blank notes as literal `\N`. It preserves nonblank text, numeric spellings, 55 income zeros and all 31 fields. The canonical file adds three provenance fields. The 27 predictors exclude SAR, optional csrNotes and the two constants ALERT and indCustReqRefund90d. The sample contains three PEP values of 1 despite the source notebook’s constant-field example. PEP stays in the contract. IDs, partitions, derived priority, references and reviews stay outside the model.

## Populations and preprocessing

All 10,000 structured predictor combinations were distinct after numeric normalization. The [partition procedure](../configs/csv_followup_audit_v1.json) reserved 20%, sorted the remaining records back into source order, then set aside 25% of those. Both splits stratified on SAR alone with seed 20261004. The original policy-development and reserved-final subsets of 2,000 each were later combined into one 4,000-alert evaluation. **The evaluation population had prior exposure.** Earlier descriptive exploration and remote evaluation used this population. Model refinement also followed the initial local evaluation. The full extent of prior exposure is unknown. Treat these figures as internal results.

For the 6,000 development alerts, the study used five shuffled folds stratified jointly on SAR and project priority. The split started in source order with seed 20261018. Each fold used 4,800 training and 1,200 validation cases. Each candidate contributed one held-out score per development case. The training scope guard checks row identities before any learned transformation.

- State and Know Your Customer (KYC) score use training-fitted one-hot encoding, ignoring unknown categories. The selected forest has 9 state indicators, 7 KYC indicators and 25 numeric fields.
- Logistic regression (LR) and neural models standardize numeric fields, fit a training median and scaler for income, and add an income missingness flag. Random Forest (RF) and histogram gradient boosting (HGB) leave numeric inputs unscaled and preserve missing income natively. The experiment leaves a general income treatment open.
- To choose the number of neural training epochs, each fold used a jointly stratified inner split of 4,080 training and 720 stopping cases with seed 20261018 plus the fold number. The loss had to improve by more than 0.0001, with patience 20 and at most 200 epochs. A fresh pipeline then used all 4,800 outer-training records for the selected duration.

## Development selection

The initial [comparison](../configs/model_selection_v1.json) used LR, RF, HGB and a multilayer perceptron (MLP), primary seed 20261004. The [refinement](../configs/model_refinement_v1.json) reused those four sets of scores, added two RF leaf sizes, four MLP variants, a small CPU residual network and the equal-weight average of three aligned MLP seeds (20261004, 20261005, 20261006). That produced **12 configurations** and 72,000 primary out-of-fold scores. The fixed-budget ranking analysis is a separate sensitivity check.

| Experimental floor | Review reduction | Overall SAR capture | High SAR capture |
| --- | ---: | ---: | ---: |
| Efficiency | 60% | 90% | 90% |
| Balanced | 50% | 95% | 95% |
| Coverage | 40% | 95% | 100% |

On pooled development scores, Efficiency and Balanced each considered every distinct score, zero and the next floating-point number above one. Among thresholds that met both capture floors, the procedure maximized dismissals and broke ties by choosing the smallest threshold. It kept equal scores together. Coverage used the Balanced threshold and also retained every successfully processed High case. The comparison checked all floors, including reduction. These criteria apply only to this experiment.

Eligibility required five successful folds, 6,000 valid scores and all three sets of floors. The primary criterion was the number of Balanced dismissals, followed by mean fold average precision (AP). The initial exact tie order was LR, HGB, RF, MLP. Refinement compares integer dismissal counts and treats mean AP differences within 1e-12 of the best remaining AP as ties. The [refinement configuration](../configs/model_refinement_v1.json) specifies the final tie order. F1 and F2 did not select the winner.

All 12 qualified. **RF_base dismissed 4,638 of 6,000 (77.30%)**, retained 588/616 SAR positives (95.45%) and 91/95 High positives (95.79%) under Balanced. RF_leaf1 dismissed 4,637, so no tie breaker was needed. One case does not establish statistical superiority. These estimates reflect development selection. The selected RF used 300 bootstrapped Gini trees, square-root feature sampling, minimum leaf size 5 and no class weighting. The initial run fitted it on all 6,000 development rows after freezing selection. Refinement reused that artifact and the evaluation predictions.

## Frozen evaluation

| Mode | Full-precision threshold | Additional rule |
| --- | ---: | --- |
| Efficiency | 0.19088491043724937 | None |
| Balanced | 0.16040515630453706 | None |
| Coverage | 0.16040515630453706 | Retain valid High cases |

Retain a processed alert when its score is at least the threshold or its Coverage rule applies. KYC 0–2 is Standard and 3–6 is High under this project policy. Unsupported KYC or an unusable score gives **Not processed**, with no business decision and manual review required. Failed rows remain in the population denominators without dismissal or capture credit. Reduction divides successful dismissals by all alerts. Capture divides successful positive retentions by all positives in the relevant population. A zero positive denominator is undefined.

The evaluation contains 611 High cases, including 56 positives. Balanced missed 10 of 410 positives. Capturing 56/56 High positives yields a descriptive 95% Wilson interval of roughly 93.58% to 100%. It provides limited evidence for future populations. Balanced retained 155 of the 611 High alerts. Coverage retained all 611, adding 456 reviews without further positive captures. Compare these [historical results](../results/final_policy_metrics.csv) with the [fictional examples](interpretation.md) to see how the override works.

## Diagnostic metrics

SAR=1 is the positive class. The [diagnostic table](../results/final_default_classification.csv) reports evaluation ROC-AUC 0.9476 and AP 0.6272 using continuous scores. AP sums precision weighted by recall increments. A separate diagnostic cutoff of 0.5 yielded F1 0.5277 (176 true positives, 81 false positives, 234 false negatives and 3,509 true negatives). None of the routing policies used this cutoff.

Pooled RF development ROC-AUC was 0.9485 and AP 0.6238, while the mean of five fold APs was 0.6312. The scores are uncalibrated. These experimental policies have no production approval or measured staffing benefit.
