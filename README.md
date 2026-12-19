# TrueFlag AI — Explainable Machine Learning for AML Alert Triage

**[Open live workspace](https://hmitm.github.io/trueflag-aml-research/)** · [Try the policy simulator](https://hmitm.github.io/trueflag-aml-research/ui/policy_demo.html) · [My contributions](CONTRIBUTIONS.md) · [Methods](docs/methods.md)

**How much can a bank reduce its anti-money laundering (AML) review queue while keeping alerts that led to a suspicious activity report (SAR)?** I compared three review policies on 10,000 synthetic alerts from [DataRobot](data/README.md). Each policy used the same Random Forest score for a given alert. A SAR label records a reporting outcome, not proof of wrongdoing.

In the 4,000-alert evaluation, **Balanced reduced the review queue by 74.90%** and retained **400 of 410 SAR-positive alerts**, including all 56 high-priority positives. Ten SAR-positive alerts fell outside the queue.

I’m Zheng. This is my part of the Penn State AI 894 Team 3 capstone. I prepared the data, compared models, evaluated the routing rules and built the interface for inspecting individual scores.

## Explore the case workspace

The interactive demo opens with **84 fictional cases**. A separate 96-tree forest produced 81 scores and TreeSHAP explanations. Three cases intentionally have no score. The original 300-tree study appears only as aggregate results.

[![Administrator view showing a fictional alert, its route, threshold and signed TreeSHAP contributions](docs/images/workspace.png)](https://hmitm.github.io/trueflag-aml-research/)

### A one-minute walkthrough

1. [Open the workspace](https://hmitm.github.io/trueflag-aml-research/) in a browser. No installation or account is needed.
2. Switch **Demo role** to **Administrator**. On `LAB-002`, select a scoring factor to inspect its value in Evidence. Expand **All 27 factors and calculation** to check the sum.
3. Choose **All cases**, search for `LAB-083` and compare the modes. Apply **Efficiency**. The score stays fixed while the route changes.
4. Try `LAB-004` under **Coverage** to see the High-priority override. For `LAB-014`, the missing score requires manual review even under Coverage.

**Prefer to work offline?** Extract the repository and open [`ui/workspace.html`](ui/workspace.html) in a browser with JavaScript enabled. Keep the adjacent `workspace` folder in place. The [standalone simulator](ui/policy_demo.html) also runs offline.

The [workspace guide](docs/workspace.md) covers reviews, local drafts, export and reset. **Data mode** accepts a [validated local JSON batch](docs/local-batches.md) in memory. Use fictional data in the hosted demo.

## Historical study results

In the **4,000-alert evaluation**, Balanced kept 70 more alerts in review than Efficiency and captured 22 more SAR positives. Coverage added another 456 reviews with no additional positive captures in this sample. All 4,000 alerts had usable scores.

![Bar lengths show the retained share of 4,000 alerts. The columns give retained counts, dismissal rates and SAR captures.](results/policy_tradeoffs.svg)

| Policy | Retained | Dismissed | Review reduction | SAR retained | High-priority SAR retained |
| --- | ---: | ---: | ---: | ---: | ---: |
| Efficiency | 934 | 3,066 | 76.65% | 378 / 410 | 52 / 56 |
| Balanced | 1,004 | 2,996 | 74.90% | 400 / 410 | 56 / 56 |
| Coverage | 1,460 | 2,540 | 63.50% | 400 / 410 | 56 / 56 |

[Evaluation results](results/final_policy_metrics.csv) measure review volume in alerts. The study did not measure analyst time. Only 56 of the 611 High-priority alerts were SAR positive. Capturing all 56 gives a descriptive 95% Wilson interval of about 93.58% to 100%. The evaluation population had prior exposure, including earlier remote evaluation. Generalization to new populations remains untested.

**Development used a separate 6,000 alerts.** Among [12 configurations](results/candidate_decisions.csv), RF_base led RF_leaf1 by just one Balanced dismissal, 4,638 to 4,637. This margin gives little evidence of superiority. The [methods](docs/methods.md) explain selection, evaluation history, thresholds and limitations.

## Check the saved results

Run these commands from the repository root with standard-library Python 3.11.

```bash
python3 -B tools/verify_aggregates.py
python3 -B tools/figures.py
```

The first checks arithmetic and consistency across the saved summaries. The second rebuilds both charts in memory and checks their bytes. Neither command produces predictions or independently verifies capture against labels.

- [Fictional data generation, independent forest and TreeSHAP checks](docs/demo-model.md)
- [Reproduction guide and research tests](docs/reproduction.md)
- [Policy examples, local attribution and global permutation importance](docs/interpretation.md)
- [Development policies](results/development_policy_metrics.csv), [pooled development diagnostics](results/pooled_classification.csv) and [evaluation diagnostics at 0.5](results/final_default_classification.csv)
- [Research code](src/trueflag/) and [data provenance and notices](data/README.md)

## Copyright & Attribution

© 2026 Zheng. This notice covers only [my original contributions](CONTRIBUTIONS.md) to the Penn State AI 894 Team 3 capstone and this portfolio. Please ask before reusing or redistributing my code or writing.

The study used [DataRobot’s synthetic AML dataset](data/README.md). This repository shares aggregate results and independently generated demo cases. It does not include the original records or grant rights to teammates’ work or third-party materials.
