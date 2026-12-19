# Contributions

I’m Zheng Tang. This repository presents my work on alert routing within the Penn State AI 894 Team 3 capstone. Team 3 provided the broader project and integrated application. The scope here is the research I contributed and an offline demonstration of the policies.

| Research contribution | Implementation and evidence |
| --- | --- |
| Preserved field values, defined the predictor contract and separated development from evaluation | [Cleaning](src/trueflag/datarobot_cleaning.py), [field contract](configs/datarobot_cleaning_v1.json), [duplicate checks and partitioning](src/trueflag/csv_followup.py) |
| Compared structured models, constrained training to the intended rows and selected thresholds | [Preprocessing and training guard](src/trueflag/model_feasibility.py), [selection](src/trueflag/model_selection.py), [refinement](src/trueflag/model_refinement.py), [residual network](src/trueflag/tabular_residual.py) |
| Evaluated capture and workload, including a separate fixed-budget comparison | [Policy metrics](results/final_policy_metrics.csv), [budget analysis](scripts/review_budget_lib.py) |
| Investigated individual score attribution and global model reliance | [TreeSHAP and field grouping](src/trueflag/explanations.py), [permutation summary](results/permutation_summary.csv) |
| Explored lexical retrieval and measurement of evidence coverage separately from alert prediction | [BM25](src/trueflag/retrieval.py), [evidence scoring](src/trueflag/evidence.py) |

## Interface engineering

I developed the case review interface to connect a queue decision to a model score, its contributing fields and a human review record. The [public workspace](ui/workspace.html) retains the Analyst and Administrator views, evidence links, signed explanations, policy comparisons, review history and draft workflow. The [application code](ui/workspace/app.js) keeps policy runs distinct from human actions.

## Portfolio edition

This edition adds [fictional inputs and an independent teaching model](tools/build_demo.py), [local JSON validation](ui/workspace/batch.js), [browser tests](tests/browser.cjs) and a [supplementary rule simulator](ui/policy_demo.html). Those additions illustrate the engineering workflow. They contribute no observations or performance estimates to the original study. The [aggregate checker](tools/verify_aggregates.py) was supplied with the independent review and is included unchanged.

This portfolio makes no ownership claim over the integrated platform, teammates’ work, external data or regulatory materials. [Source credits and notices](data/README.md) distinguish those materials from the research methods presented here.
