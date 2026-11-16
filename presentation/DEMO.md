# Short demo: evidence before diagnosis

Use during slide 11. Target: **60–75 seconds**. The main presentation remains
usable offline through its sanitized before/after illustration.

## Preferred: saved replay

1. Open `http://127.0.0.1:8000/#incidents` before presenting.
2. In **Saved runs**, select `d98125af-700a-4c5f-aea5-e63940b8c947`
   (`lora-v2-json`, completed). Loading a saved run does not load GPU weights.
3. Show its **captured** status: Running, ready=true, restart count 0, successful
   startup logs. Say “This snapshot showed no supported current failure.”
4. Show `insufficient_evidence` and **Model uncertainty: yes**, then follow a
   status/log citation back to the supplied observation.
5. Explain that the model itself abstained. The application did not replace a
   failure diagnosis. Original raw answers and provenance remain inspectable.
6. Acknowledge the generation note: the root-cause field reached its character
   limit and ends with a fragment. Valid JSON does not guarantee complete prose.

Optional before/after: open original run
`a3061821-aba3-49ff-b380-f70884ad58b2` to show the preserved crash proposal marked
**Diagnosis not supported**. Reopen the v2 saved run. Their input bytes match.
Do not imply that a captured snapshot proves the cluster's current health.

## Optional fresh collection

Only if there is enough time and the existing cluster connection is available:
open **Live Kubernetes**, enter the authorized namespace (local setup uses
`app-staging`), list pods, select a pod/container, and capture a preview. Logs are
optional. Review the snapshot, then choose **LoRA v2 · structured JSON · abstention
trained** and run. This loads a fresh worker and can take longer than the demo slot.
All collection is read-only; suggested checks are not executed.

To restart the existing local setup:

```bash
make web-showcase KUBE_CONFIG=~/.kube/booklet.sa-k3s.yaml KUBE_CONTEXT=default
```

The retained selected tensor must be present. A Git clone alone does not include
adapter weights; restore the documented artifacts before planning fresh inference.

## Fallback and wording

If the UI, GPU, or cluster is unavailable, stay on slide 11 and explain the
sanitized replay. Do not fabricate a successful live run or present the illustrated
response as a fresh result. This replay is **one unscored example**, not part of
Study A's 50 cases or Study B's 36 views. Study B used raw 512-token decoding;
this UI uses separate JSON constraints and the minimum-category evidence screen.
