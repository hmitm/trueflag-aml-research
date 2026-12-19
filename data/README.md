# Data provenance and notices

The study used the synthetic alert sample documented in the [DataRobot AML accelerator](https://docs.datarobot.com/en/docs/get-started/how-to/biz-accelerators/money-launder.html). DataRobot supplied the sample. The model comparison used local Python estimators. The source includes 10,000 existing alerts, 31 fields and 1,026 positive SAR dispositions. The label represents a reporting outcome. Neither class establishes whether criminal activity occurred.

The upstream page is the starting point for anyone considering separate access under the applicable terms. The study recorded `DR_Demo_AML_Alert_train.csv` on September 19, 2026. Its source location is unversioned. The [schema and integrity configuration](../configs/datarobot_cleaning_v1.json) records the studied file’s size of 1,173,987 bytes and SHA-256 of `b6507b21474f04d3848f36c37d18e3510ccc38188c65a28629f6e4e380a34244`.

The [DataRobot notebook at the recorded commit](https://github.com/datarobot-community/ai-accelerators/blob/d4a7632d5232921d428d8f11bd6151f46d87f3c7/use_cases_and_horizontal_approaches/anti-money-laundering/Anti-Money%20Laundering%20%28AML%29%20Alert%20Scoring.ipynb) states “All datasets are Copyright YEAR DataRobot, Inc. All rights reserved.” YEAR appears literally in that notice. The notebook refers to the [DataRobot Tool and Utility Agreement](https://www.datarobot.com/wp-content/uploads/2021/07/DataRobot-Tool-and-Utility-Agreement.pdf). This repository grants no rights to the source data.

## What is included

The [results directory](../results/) contains six aggregate study tables and two charts. No historical observations, notes, source-row identifiers, individual scores, local attributions, trained models or review exports are included.

The [workspace batch](../ui/workspace/demo.js) and [four-case import example](../examples/local_batch.json) were generated from scratch. Their only connection to the study is the feature contract, policy definitions and research methods. The [generator](../tools/build_demo.py) uses fixed random seeds, invented distributions and a separate artificial target. It has no input for source observations. All practice notes are newly written. All interface screenshots show this fictional demonstration. The [supplementary simulator](../ui/policy_demo.html) uses three manually entered illustrations.

Optional [local research batches](../docs/local-batches.md) remain the responsibility of their owner. Keep authorized inputs and exported reviews outside the repository. The [supported checks](../docs/reproduction.md) need no source dataset.

## Separate retrieval research

The historical evidence pilot drew on 31 CFR 1020.320, FinCEN’s 2021 and 2025 FAQs and SAR filing instructions, and the FFIEC manual’s customer due diligence, SAR and Appendix F materials. The agencies and publishers retain their respective notices. The repository includes the [retrieval settings](../configs/regulatory_retrieval_v1.json) and research code only. These documents supplied neither training examples nor labels. No passages, question set or legal guidance are provided.
