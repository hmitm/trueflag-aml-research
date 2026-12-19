# Reviewing a case offline

Open [workspace.html](../ui/workspace.html) in a browser with JavaScript enabled. Extract the entire folder first. The browser reads bundled files directly. The editable role control changes visibility without authenticating users.

![Analyst view showing the fictional queue, deterministic overview, linked fields and review form](images/analyst.png)

## Start in Analyst

The four totals cover the whole active batch. Select one to filter the queue. **Needs attention** includes retained and unprocessed cases, open reviews and cases that require a recheck. The queue shows 25 records per page. Sort by priority, model score or input order. Search by ID or position. If a filter hides a match, use **Search all cases**.

- **Evidence** shows a deterministic overview. Select a field reference to open its row, or expand **Structured evidence**. Additional fields and the original input values are available inside. Focus or hover over a field label for its definition.
- **Reference guide** offers review questions that link to the current case’s fields. It does not retrieve regulations. No regulatory passages or generated answers are included.
- **Activity** records system routes and human actions separately. Arrow keys, Home and End navigate the tabs.

## Inspect the score as Administrator

Select **Administrator**. Expand **All 27 factors and calculation**. The two largest material effects appear in the summary, with an opposing effect when available. The full table ranks all signed effects by absolute magnitude. Hover over a number for additional precision. Select a factor to jump to its evidence row.

Choose **All cases** before searching. To switch policy, select a mode and press **Apply policy**. An unapplied selection leaves the results unchanged. The same score drives all three comparisons. Review **System details** for the historical evaluation table and global permutation chart. As Administrator, use **Historical policy** to compare the three evaluation cards. This selector leaves the active batch unchanged.

| Fictional case | Try this |
| --- | --- |
| `LAB-002` | Inspect positive and negative contributions and follow a link to the supporting field. |
| `LAB-083` | Compare Balanced and Efficiency. Changing policy changes the route without changing the score. |
| `LAB-004` | Apply Coverage and inspect why priority overrides the low score. |
| `LAB-014` | A High case without a score stays unprocessed under every mode. |
| `LAB-001` | Inspect missing income and the absent optional note. A valid prediction is still available. |

## Record, change and export a review

1. Use **Go to review**. Select **Continue review** to keep a case open. **Review completed** requires a human disposition. A recommendation does not file a SAR.
2. Use **Save review** to submit. An edit saved later adds a new entry to Activity. Earlier submissions remain linked to their original policy runs. A changed route after completion prompts a recheck. **Reopen for review** adds a human action to a dismissed case without changing the route.
3. A demonstration draft normally survives case switches and reloads in the same browser profile and file location. Browser storage can be disabled or cleared. Check the storage notice and use fictional text only. In [local research mode](local-batches.md) drafts survive case switches only within the current in-memory session.
4. As Administrator, **Export review records** downloads a JSON file for the entire batch, regardless of filters. It contains the batch and model IDs, all run IDs, policy settings, case IDs, routing outcomes and submitted reviews with notes and timestamps. Drafts, input fields, source notes, individual scores and contribution vectors are omitted. Keep exports private. They cannot be reimported as case batches.
5. **System details → Reset session** clears the active batch’s review history, drafts and policy runs after confirmation. It restores Balanced and the Analyst view. Switching between demo and local research uses separate state even for matching case IDs.

The [standalone policy simulator](../ui/policy_demo.html) remains available for direct threshold experiments. Its inputs are manually entered examples. It shares no session with the workspace.
