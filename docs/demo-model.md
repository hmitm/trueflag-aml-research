# The fictional model behind the workspace

The [workspace](../ui/workspace.html) lets a reader follow a prediction through a policy rule to a review record. A small, separately trained forest makes it possible to inspect genuine individual explanations while keeping historical records and fitted trees out of the repository.

| Property | Historical experiment | Demonstration |
| --- | --- | --- |
| Inputs | 10,000 synthetic DataRobot alerts | 4,096 invented training rows and 84 new display cases |
| Target | Source SAR disposition proxy | Arbitrary binary teaching signal |
| Forest | 300 trees, minimum leaf size 5 | 96 trees, minimum leaf size 8, maximum depth 8 |
| Income | Native missing values in the selected forest | Training median for missing income, zeros preserved |
| Outputs shown | Aggregate tables and charts | 81 individual scores and 81 grouped explanations |
| Evaluation | [Previously examined internal population](methods.md) | No evaluation labels or performance estimate |

## How generation works

1. The [generator](../tools/build_demo.py) reads the names and order of the 27 predictors from the [field contract](../configs/datarobot_cleaning_v1.json). It generates amounts, counts, categories and missing values with independent Python random streams seeded 11703 for training and 95302 for the display batch. For example, purchase count times average size sets spending, and cash-like payments cannot outnumber payments. Practice notes are short original templates. No source observations, estimated source distributions or fitted research objects are inputs.
2. A Bernoulli draw with a logistic probability defines a toy class for each training example. The logit uses invented weights for merchant credits, overpayment, refund requests, cash-like payments, unmatched credits and KYC. The exact expression is in `toy_target`. This target has no reporting or criminal interpretation. The display cases receive no target labels.
3. A training-fitted encoder expands nine states and seven KYC levels into indicators. Adding 25 numeric dimensions yields 41 model inputs. Income uses the training median only when absent. The interface preserves the original missing field. The forest uses seed 8403, one worker and the settings above. Its score is the class-1 output from `predict_proba`. The fixed, compact forest keeps local regeneration inexpensive and supports exact tree-based attribution.
4. The generator leaves `LAB-014`, `LAB-040` and `LAB-067` out of scoring. It assigns no substitute values. A missing score has no route. These cases require manual attention. Missing income alone does not prevent a prediction.
5. The [research TreeSHAP kernel](../src/trueflag/explanations.py) uses `TreeExplainer` with `tree_path_dependent` perturbation, raw model output and exact computation. It checks that the explainer’s model output agrees with the forest within 1e-12. It takes the class-1 contributions and sums encoded categories back into their original fields. For every scored case, the reference plus 27 signed effects must match the score within 1e-8. The reference reflects the trees’ training paths. Feature grouping can conceal offsetting effects and does not estimate a separate grouped-player game.
6. The [bundled batch](../ui/workspace/demo.js) and [JSON example](../examples/local_batch.json) carry inputs and results only. No trained model is serialized. The example uses four cases from the invented batch and deliberately omits one otherwise available explanation. The [local contract](local-batches.md) describes the alignment checks.

## What the workspace demonstrates

The historical thresholds are applied unchanged for teaching. They were never optimized for this invented population. The following counts describe only the fictional batch.

| Mode | Retained | Dismissed | Not processed |
| --- | ---: | ---: | ---: |
| Efficiency | 31 | 50 | 3 |
| Balanced | 36 | 45 | 3 |
| Coverage | 60 | 21 | 3 |

A high score indicates a larger model output for the artificial class. It has no validated operational meaning. The demonstration cannot measure SAR capture, accuracy, fairness or analyst time. See [reproduction](reproduction.md) for the optional byte comparison and [interpretation](interpretation.md) for local versus global explanations.
