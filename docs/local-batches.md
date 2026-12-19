# Local research batches

Choose **Data mode → Choose file** in the [workspace](../ui/workspace.html), select [examples/local_batch.json](../examples/local_batch.json) and press **Open local batch**. The four invented cases include an explanation, a missing explanation, a priority override under Coverage and an unavailable score. Opening a local batch starts in Analyst. Choose All cases to see the entire set.

Only use authorized, trusted files. The browser reads UTF-8 JSON directly. It makes no model calls or uploads and has no importer for code, model binaries, review exports or raw CSVs. A raw feature table alone cannot reproduce historical predictions or explanations. A separate authorized scoring workflow must supply those values.

## Version 1 contract

Use a single JSON object, at most 16 MiB. All keys below are required, even when their value can be `null`. Duplicate keys and unexpected properties, including source dispositions and split labels, are rejected. Identifiers start with an uppercase ASCII letter and have up to 40 characters drawn from uppercase letters, digits, underscores and hyphens.

| Key | Required value |
| --- | --- |
| `schema` | `trueflag-batch-v1` |
| `batchId`, `modelId` | One identifier each. Use a distinct model ID for each version. |
| `fields` | The exact ordered list of 27 `proposed_structured_predictors` in the [field contract](../configs/datarobot_cleaning_v1.json). |
| `encoded` | 41 unique names in model order. Start with nine `state_XX` indicators using two uppercase letters each, then `kycRiskScore_0` through `kycRiskScore_6`, then the 25 other fields in contract order. |
| `baseScore` | Finite class-1 TreeSHAP reference between 0 and 1 inclusive. May be `null` when no explanation is supplied. |
| `cases` | Array of 1 to 5,000 objects, one per distinct ID. |

Each case must have the following six keys.

| Key | Required value |
| --- | --- |
| `id` | Unique case identifier. Use a local alias without personal information. |
| `values` | Exactly the 27 fields. State must have an indicator in `encoded`. KYC is an integer from 0 to 6. Counts beginning with `nbr` and tenure in months are nonnegative integers. Home ownership, overpayment and PEP indicators are 0 or 1. Only income can be `null`. All numeric values must be finite JSON numbers from 0 to the largest safe JavaScript integer. |
| `note` | Optional text up to 2,000 UTF-16 code units or `null`. Display only. |
| `prediction` | `null` for unavailable, otherwise an object with `caseId`, `modelId` and `score`. Both IDs must match. Supply a finite number in [0, 1]. |
| `explanation` | `null` or an object with matching `caseId`, `modelId`, identical `score` and `contributions`. An explanation requires a prediction. Supply 27 finite signed values ordered by `fields` after summing encoded TreeSHAP values within each original field. The absolute reconstruction error must be at most 1e-8. |
| `digest` | Lowercase SHA-256 in hexadecimal for the ordered values below. |

## Binding inputs to outputs

The [Python producer](../tools/build_demo.py) implements `record_digest(batch, row)`. The [browser reader](../ui/workspace/batch.js) independently checks the same digest with Web Crypto. Join the following sequence with the ASCII vertical bar character and hash its ASCII bytes, without a trailing separator or newline.

1. Schema, batch ID, model ID and case ID.
2. The 27 field names, the 41 encoded names and the reference score.
3. Input values in `fields` order, followed by the prediction score or null.
4. All 27 grouped contributions, or one null token when unavailable.

Strings are literal. Represent each number as the 16 lowercase hexadecimal digits of its big-endian IEEE 754 binary64 encoding. Use `~` for null. Notes are excluded. The digest can detect accidental misalignment. It cannot authenticate authorship, certify a model or prove that an uploaded vector was computed by TreeSHAP.

## Session boundaries

A failed import leaves the current batch intact. Missing predictions produce **Not processed** with manual review required. A missing explanation leaves a valid prediction usable. Local inputs, drafts and reviews are held in page memory only. Switching to another batch, reloading or closing discards them. **Return to demo** restores the separate fictional session. The app does not provide encrypted storage, access control or secure erasure.

Administrator exports contain case IDs, review notes and routing history. They are ordinary local files. Keep them and all research batches outside this repository. See the [workspace guide](workspace.md) for the export and reset behavior.
