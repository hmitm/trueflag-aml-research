# How to read a route and a score

## Trace a workspace decision

In the [workspace](../ui/workspace.html), choose Administrator and find `LAB-004` under All cases. Coverage retains this invented case even though its score falls below the threshold. Its positive and negative contributions explain how the **demo forest** produced that score. The High-priority rule explains why the case stays in review. Changing modes changes neither the prediction nor its contributions.

The [generation procedure](demo-model.md) produces actual TreeSHAP values for the fictional inputs. They have no role in the historical evaluation. In local research mode, missing explanations leave a valid route intact.

## One score, three policies in the supplementary simulator

Use the [standalone simulator](../ui/policy_demo.html) to explore the [Python rule](../src/trueflag/policy.py). Each row below is fictional. KYC means Know Your Customer.

| Starting example | Score | KYC | Efficiency | Balanced | Coverage |
| --- | ---: | ---: | --- | --- | --- |
| Between thresholds | 0.17 | 2 | Dismiss | Retain human review | Retain human review |
| High priority | 0.08 | 4 | Dismiss | Dismiss | Retain human review |
| Missing score | Missing | 4 | Not processed | Not processed | Not processed |

The first score is at least 0.16040515630453706 and below 0.19088491043724937. The second falls below both thresholds. Coverage still keeps it because KYC 4 is High. Try KYC 2 and 3 to see where that override begins. Changing KYC here holds the score fixed to isolate the policy. The historical model itself used KYC as an input.

The score must be finite and between 0 and 1 inclusive. KYC must be an integer from 0 through 6. Invalid or missing inputs give **Not processed** under every policy, with manual review required and no business decision. **Reset** restores the selected example’s inputs and default mode.

**Dismiss** and **Retain human review** describe queue routing. Analyst status, such as **Continue review** or **Review completed**, is separate. Only a human can decide whether to **Close — no SAR recommended** or **Recommend SAR filing**. The simulator performs none of those analyst actions. Optional supporting evidence cannot override a valid route.

## Which predictors mattered across historical development?

![Six largest mean drops in average precision after shuffling one predictor](../results/reliance.svg)

The [permutation summary](../results/permutation_summary.csv) measures global reliance. Each original predictor was shuffled before preprocessing ten times in each of five development validation folds, with seed 20261018 plus the fold number. The fitted forest stayed fixed. Across those 50 shuffles per predictor, average precision (AP) fell by about 0.2304 on average for total merchant credits and 0.0397 for customer refund requests. Correlation can redistribute or mask importance. These averages cannot explain an individual alert.

## What did local attribution measure?

The [TreeSHAP implementation](../src/trueflag/explanations.py) explains the forest’s uncalibrated class-1 output relative to a reference based on training path counts. It checks the internal model score, computes signed contributions for 41 encoded dimensions, then adds them within each of 27 original fields. The reference plus the grouped sum must reconstruct the score within an absolute tolerance of 1e-8.

Grouping can hide cancellation and differs from recomputing Shapley values with the original fields as players. Correlated inputs can share attribution. A contribution establishes neither intent nor the effect of changing an input. Only the fictional workspace and compatible local imports display individual explanations. The supplementary simulator shows policy reasoning alone.

## What about supporting evidence?

A separate exploratory BM25 [pilot](../configs/regulatory_retrieval_v1.json) used seven source snapshots, 99 chunks and 96 indexed chunks. It measured whether retrieved text and linked context covered developer-authored requirements. Of 16 answerable questions, 15 had at least one supporting unit and 13 had complete evidence. Four unsupported questions received no accuracy score. These historical observations have no independent expert validation. The [retrieval](../src/trueflag/retrieval.py) and [coverage](../src/trueflag/evidence.py) code can be inspected without a corpus. The test suite uses a tiny invented corpus.
