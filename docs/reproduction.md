# Reproduction guide

Copy or extract this repository to a folder of its own. Run the commands from the directory containing [README.md](../README.md). The browser demo and aggregate checks work independently of the research packages. No account, web server, source dataset or external service is needed.

## Open the workspace

Open [workspace.html](../ui/workspace.html) from the extracted repository. Its local scripts, stylesheet and [fictional demonstration data](../ui/workspace/demo.js) are bundled. Follow the [walkthrough](workspace.md) to inspect saved predictions, explanations, policy runs and analyst actions. To try local loading, choose **Data mode** and select [local_batch.json](../examples/local_batch.json).

## Inspect the supplementary simulator

Open [policy_demo.html](../ui/policy_demo.html) as a local file in a browser with JavaScript enabled. The page contains its own styles, logic, fixed thresholds and three fictional examples. Changes take effect immediately and stay in memory. [Expected outcomes](interpretation.md) explain the rule behind each example.

For a boundary check, set KYC to 2 and paste the exact Balanced threshold from the [methods table](methods.md). Balanced and Coverage should retain the alert. Lower the score to 0.16, then change KYC to 3. Only Coverage should retain it. Clear the score to see all three policies require manual review. Select **Reset** to restore the starting example.

## Check aggregates and graphics

Both commands use only the Python 3.11 standard library. A successful run prints PASS messages and exits with status zero.

```bash
python3 -B tools/verify_aggregates.py
python3 -B tools/figures.py
```

The [aggregate checker](../tools/verify_aggregates.py) consumes six CSVs and the cleaning, selection and refinement configurations. It checks table identities, confusion counts, denominators, rates, Wilson intervals, study floors, Coverage totals, the development selection margin and the ordering of the six plotted predictors. It checks the range of reported AP and ROC-AUC. It cannot recover rankings, produce predictions or independently verify capture against source labels.

The [chart generator](../tools/figures.py) compares generated SVG bytes with both checked-in figures. The optional command `python3 -B tools/figures.py --write` overwrites those two figures from the saved aggregate tables.

## Exercise research code

Use Python 3.11 and the four direct dependencies in [requirements.txt](../requirements.txt). The tested interpreter was Python 3.11.14. If these packages are absent, install them in a suitable Python environment using `python3 -m pip install -r requirements.txt`. Installation needs a package index or a local wheel cache. Once the packages are available the tests work offline.

Run without optimization because some research checks use Python assertions.

```bash
python3 -B -m unittest discover -s tests -v
python3 -B scripts/test_review_budget_analysis.py
```

- [Research tests](../tests/test_research.py) construct the four base pipelines and compare their parameters, column handling and training guard with the configurations. They also exercise failure accounting, tie handling, eligibility, ranking, attribution grouping and retrieval on fixtures.
- [Simulator tests](../tests/test_simulator.py) read the inline examples and full threshold strings and check them against the evaluation table and Python rule. These tests exercise the data contract. Use the browser for the JavaScript interaction check.
- [Budget tests](../scripts/test_review_budget_analysis.py) check fixed-size ranking, boundary ties, zero denominators and Wilson intervals. A fixed budget can split tied scores by a deterministic key. The study policies always keep score ties together within the same priority rule.

## Verify the enhanced edition

The same unit test command runs [workspace tests](../tests/test_workspace.py) for field alignment, digests, score reconstruction, policy outcomes and the historical tables displayed in System details. Those checks use the four research packages above and do not fit a model.

For a full interaction run, use Node.js 18 or later and a locally installed Chromium executable. Replace `chromium` with the executable name or its quoted path. The [browser driver](../tests/browser.cjs) uses Node built-ins and Chromium’s debugging pipe. It creates and removes a temporary browser profile and exercises downloads with fictional data. The tested setup used Node.js 18.19.1 and headless Chromium 134.0.6998.35 on Linux.

```bash
node tests/browser.cjs chromium
```

For optional [demo regeneration](demo-model.md), use Python 3.11 with the packages in [requirements-demo.txt](../requirements-demo.txt). The installation step needs a local package cache or package index if these packages are missing. Run in an isolated environment if they conflict with existing packages.

```bash
python3 -m pip install -r requirements-demo.txt
python3 -B tools/build_demo.py
```

This command trains only the independent demonstration forest, computes its predictions and TreeSHAP values, and verifies both generated artifacts byte for byte. It leaves the files unchanged by default. The explicit `--write` option replaces only the two demonstration artifacts. The interface does not require this step.

## Limits of historical reproduction

The [research modules](../src/trueflag/) preserve methods for inspection. The partition configuration describes the earlier split protocol. The later [selection](../configs/model_selection_v1.json) and [refinement](../configs/model_refinement_v1.json) configurations describe the model comparison. The historical CPU residual network used PyTorch. The [attribution kernel](../src/trueflag/explanations.py) expects SHAP 0.51.0 and a prepared forest context. PyTorch is unnecessary for all supported workflows. Only optional demonstration regeneration requires SHAP.

The public files support aggregate checks, deterministic figures, fixture tests and offline case review. Rebuilding the study would require separately authorized [source data](../data/README.md), exact split and prediction records, fitted artifacts and the original experiment orchestration. There is no historical refit, split replay, prediction regeneration, historical SHAP recomputation or live retrieval workflow.
