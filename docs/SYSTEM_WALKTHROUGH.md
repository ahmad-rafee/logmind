# LogMind system walkthrough

This guide explains the current system in plain language, from choosing a container to reviewing an answer. It uses invented examples, not captured cluster data. Abbreviations and technical terms are defined at the end.

LogMind helps a person interpret Kubernetes evidence. It proposes a supported failure category or says that the supplied evidence is insufficient. It currently performs **on-demand snapshot analysis**: it does not continuously monitor the cluster or automatically update a diagnosis when the cluster changes.

## 1. The complete journey

```mermaid
flowchart TD
    A[Select namespace, pod, and container] --> B[Capture status, events, and optional logs]
    B --> C[Preview the evidence snapshot]
    C --> D[Submit incident ID and observations]
    D --> E[Create a diagnosis job]
    E --> F[Run the selected local model or rules]
    F --> G[Validate format, fields, and references]
    G --> H[Screen category evidence separately]
    H --> I[Review answer, uncertainty, and citations]
    I --> J[Save or export the run]
```

The live cluster is one input source. You can also browse the frozen synthetic dataset, import supplied cases, or reopen a saved run. Those routes join the same evidence-to-diagnosis flow without requiring a fresh cluster capture.

## 2. Choose what you want to investigate

Suppose an application runs inside Kubernetes. In the web UI, you choose:

| Selection | Example | Meaning |
| --- | --- | --- |
| Namespace | `demo-staging` | A named scope that groups resources in a cluster. |
| Pod | `orders-api-7c9b-x2m4p` | The particular application instance to inspect; a pod can contain several containers. |
| Container | `orders-api` | The specific application process environment inside that pod. |

The live collector accepts a **regular container** belonging to the selected pod. An initialization container, which runs during pod startup, is outside this selection path.

The server uses its configured Kubernetes connection and context. The browser does not receive the connection's credentials. Choosing one container matters: an error from a neighboring container does not establish that your selected container failed.

## 3. Capture evidence from Kubernetes

When you request a snapshot, the server uses `kubectl` to make bounded, read-only requests. It collects:

- **Metadata:** selected namespace/pod/container, capture time, restart count, and identifying context.
- **Status:** the pod phase and the selected container's readiness and current state.
- **Previous termination information, when available:** explicitly marked as historical.
- **Events:** recent records associated with the pod. An event may concern another container or an earlier attempt.
- **Logs, if requested:** a bounded selection of the current container's log output.

A container **attempt** distinguishes executions around restarts. The collector uses the restart count to help identify the current attempt. A previous failed attempt must not automatically be treated as a current failure.

This collection happens through several requests, so a snapshot is **not atomic**: every value is not guaranteed to come from exactly the same instant. The collector reads the pod again and rejects the capture if certain identifying/state fields changed during collection. This reduces mismatches; it does not turn collection into continuous monitoring or a perfectly simultaneous capture.

Workload environment variables and Secret/ConfigMap values are excluded from this capture path. Text redaction is best effort, so review the preview before submitting it.

## 4. Understand the incident ID and observations

An **incident** is a case to investigate. It does not imply that a fault has already been confirmed.

An **incident ID** identifies that case. For a live capture, LogMind generates `live-` followed by a random UUID, such as:

```text
live-123e4567-e89b-4d3a-a456-426614174000
```

An **observation** is one piece of captured evidence. One snapshot contains several observations; the plural does not mean repeated monitoring over time.

Each observation has:

| Field | Meaning |
| --- | --- |
| `id` | A reference used to cite this observation within the case. |
| `kind` | `metadata`, `status`, `termination`, `event`, or `log`. |
| `text` | The captured information expressed as text. |
| `details` | Structured context, such as the selected container and attempt. |

The live collector assigns an ID using the kind and its position in the observation list. For example, `log-3` means the third observation is a log observation. It does not mean the third line of a log file. A single log observation can contain many log lines.

Here is a simplified, schema-shaped input for one capture:

```json
{
  "incident_id": "live-123e4567-e89b-4d3a-a456-426614174000",
  "observations": [
    {
      "id": "metadata-1",
      "kind": "metadata",
      "text": "Selected container orders-api; current restart count 0.",
      "details": {
        "namespace": "demo-staging",
        "pod": "orders-api-7c9b-x2m4p",
        "container": "orders-api",
        "attempt": 0
      }
    },
    {
      "id": "status-2",
      "kind": "status",
      "text": "{\"phase\":\"Running\",\"ready\":true,\"state\":{\"running\":{}}}",
      "details": {
        "namespace": "demo-staging",
        "pod": "orders-api-7c9b-x2m4p",
        "container": "orders-api",
        "attempt": 0
      }
    },
    {
      "id": "log-3",
      "kind": "log",
      "text": "Server started successfully. Listening on port 8080.",
      "details": {
        "namespace": "demo-staging",
        "pod": "orders-api-7c9b-x2m4p",
        "container": "orders-api",
        "attempt": 0
      }
    }
  ]
}
```

Actual captures include additional metadata. The important structure is **one case identifier plus a list of evidence records**.

## 5. Preview and submit the snapshot

You inspect the captured evidence before running diagnosis. If logs were not requested or could not be collected, the UI reports the limitation. Missing evidence should influence how confidently the case can be interpreted.

When you submit, the diagnosis request contains the selected backend and an evidence-only object called `PromptInput`. That object contains only:

```text
incident_id + observations
```

“Only” refers to the top-level input fields. Observations can still contain their own metadata, text, and structured details.

For synthetic evaluation cases, the known category, expected explanation, scenario label, and expected checks are excluded from the model's input. Otherwise, the model could see the answer it is supposed to infer.

## 6. Create a diagnosis job

The server creates a **job** for executing the request. Its job ID is separate from the incident ID:

- **Incident ID:** which evidence case is being analyzed?
- **Job/run ID:** which execution produced this particular answer?

You can analyze the same saved case with two different backends. The incident ID remains the same, while each execution has its own job/run ID.

The server saves the submitted input and starts a separate worker process. The UI shows loading, running, and completion or failure states. Each model job loads its own model process; the elapsed time can therefore include startup and model loading as well as generation.

## 7. Run the selected backend

A **backend** is the method chosen to generate an answer.

| Backend | How it works |
| --- | --- |
| CPU rules | Explicit patterns look for diagnostic evidence. No language model is loaded. |
| Qwen3-1.7B base model | The local instruction-following model interprets the supplied evidence. |
| Original LoRA | The base model plus the adapter selected in the original study. |
| LoRA v2 | The base model plus the separately trained adapter that includes more abstention examples. |

The current showcase defaults to **LoRA v2 · structured JSON · abstention trained** (`lora-v2-json`). Raw-output alternatives remain available for model comparisons.

For the model path:

1. Load the pinned base model and selected adapter from local artifacts.
2. Build a prompt containing fixed instructions and the evidence-only input.
3. Convert the prompt into tokens using the model's tokenizer.
4. Generate answer tokens and decode them into text.
5. Preserve the generated response for validation and inspection.

The model receives the captured data; it does not independently query Kubernetes while answering. Running diagnosis is **inference**, not another training session. It does not update model weights.

In structured mode, decoding restricts the response to the required JSON shape and allowed references. Fields have length limits. This improves formatting but can still leave incomplete prose at a field boundary. It does not establish that the generated explanation is true.

## 8. Read the proposed answer

The model must choose one category:

| Category | Meaning |
| --- | --- |
| `container_crash` | Evidence supports an application/container crash. |
| `oom_killed` | Evidence explicitly supports termination because of an out-of-memory condition. |
| `image_pull_failure` | Kubernetes could not obtain the container image. |
| `probe_failure` | A configured startup, readiness, or liveness check failed. |
| `missing_config` | Required configuration or a referenced configuration key is missing. |
| `scheduling_failure` | Kubernetes could not place the pod on a suitable node. |
| `insufficient_evidence` | The supplied evidence does not establish one supported failure cause. |

For the running-container example above, an appropriate illustrative answer would be:

```json
{
  "incident_id": "live-123e4567-e89b-4d3a-a456-426614174000",
  "category": "insufficient_evidence",
  "root_cause": "The supplied snapshot does not establish a failure cause.",
  "evidence_ids": ["status-2", "log-3"],
  "explanation": "The captured status is Running and ready, and the supplied logs show successful startup.",
  "recommended_checks": [
    "Inspect application health checks and recent logs if a specific symptom remains."
  ],
  "uncertain": true
}
```

This example is explanatory, not a fresh model result. It says what the captured evidence supports. Running/ready status and startup logs do not prove that every application feature works or that the service remains healthy afterward.

**Abstention** means declining an unsupported failure diagnosis. `uncertain=true` is a declared uncertainty flag, not a calibrated percentage confidence score.

With different evidence—for example, an explicit `OOMKilled` termination for the selected attempt—the supported answer could instead be `oom_killed`. The system should distinguish those cases rather than always diagnosing or always abstaining.

## 9. Validate the answer at separate levels

The system keeps these checks distinct:

| Check | Question | Example failure |
| --- | --- | --- |
| JSON parsing | Is the generated text readable as JSON? | Missing comma or unfinished object. |
| Schema validation | Does it contain the required fields with the correct types and allowed values? | Unknown category or uncertainty written as a string. |
| Reference validation | Does it identify the correct incident and cite observations that exist? | Citing `event-99` when no such observation was supplied. |
| Category evidence screen | Do the cited, target-matched observations provide minimum evidence for the proposed failure category? | Claiming a crash from normal startup logs without supporting crash evidence. |
| Factual review | Are the actual explanatory claims supported by the observations? | Denying a restart when the supplied restart count is one. |

The first three checks establish structural/reference validity. The application evidence screen adds a conservative category check. Passing these checks does not verify every sentence or establish the true underlying cause.

The evidence screen records a separate assessment; it does not replace the model's raw proposal with a fabricated corrected answer. Invalid outputs and rejected proposals remain inspectable.

## 10. Review citations and suggested checks

A citation such as `status-2` links the answer to that observation. Following it lets you compare the claim with the original evidence.

A real observation ID can still be used incorrectly. You must ask both:

1. Does this observation exist?
2. Does its content support this particular claim about this container and attempt?

Recommended checks are suggestions for further inspection. The UI does not execute them, restart workloads, or change cluster resources.

## 11. Save, reopen, and export the run

Interactive jobs are saved under `experiments/runs/web/<job-id>/`. Depending on the backend and how far execution progressed, artifacts include:

| Artifact | Purpose |
| --- | --- |
| `inputs.jsonl` | The exact evidence-only input submitted for analysis. |
| `job.json`, `progress.json` | Execution identity, selected backend, and progress/error state. |
| `records.jsonl` | Authoritative response records, including invalid answers or recorded inference errors. |
| `assessments.jsonl` | Separate application evidence-screen assessments. |
| `telemetry.jsonl` | Available timing, token, and memory measurements. |
| `run.json`, `config.json` | Run provenance and model configuration, when available. |
| `source/`, `source-sha256.json` | Captured execution source and integrity hashes. |

Reopening a saved run shows its saved input and answer. It does not fetch current cluster state. A new snapshot and diagnosis are needed to investigate a newer state.

Interactive cluster results are **unscored**: there is no supplied verified answer against which to calculate accuracy. A saved demonstration is not an additional benchmark result.

## 12. Where training and evaluation fit

Training happens separately from this everyday workflow:

```text
Author scenarios and expected answers
                ↓
Create training / validation / test splits
                ↓
Train a fresh LoRA adapter on training examples
                ↓
Select a checkpoint using validation results
                ↓
Measure the selected model on the test split
                ↓
Make the retained adapter available for interactive inference
```

LoRA trains a relatively small weight adjustment while leaving the base model weights frozen. V2 includes normal-operation, recovered, unrelated-target, and incomplete-evidence examples alongside genuine failures, so abstention is part of what the adapter learns.

Training examples teach behavior; validation examples select a checkpoint; test examples measure the selected model. Related views of one scenario stay grouped, but scenario families are shared across splits, so these synthetic results do not demonstrate independent production generalization.

The original study and v2 use different test datasets. The v2 research scores used raw model output, without the UI's JSON constraints or an application override. This separates measured model behavior from interactive safeguards.

For exact outcomes, consult the [original study report](../experiments/PHASE2_FINAL_REPORT.md) and [v2 report](../experiments/ABSTENTION_V2_REPORT.md).

## 13. Abbreviations

| Abbreviation | Expansion | Meaning here |
| --- | --- | --- |
| AI | Artificial intelligence | The broad field that includes the model-based diagnosis approach. |
| API | Application programming interface | An interface through which programs request data or operations; Kubernetes exposes one. |
| CPU | Central processing unit | The general-purpose processor used by the rules backend and web service. |
| GPU | Graphics processing unit | The processor used to accelerate the local model's training and inference. |
| ID | Identifier | A reference for a case, observation, or execution. |
| JSON | JavaScript Object Notation | The structured text format used for model input and output. |
| JSONL | JSON Lines | A file format with one JSON record on each line. |
| K8s | Kubernetes | The abbreviation replaces the eight letters between K and s. |
| LLM | Large language model | A model that processes and generates language as tokens; Qwen is the local model family here. |
| LoRA | Low-Rank Adaptation | A method that trains small weight adjustments while keeping the base model frozen. |
| OOM | Out of memory | A condition represented by `OOMKilled` when Kubernetes reports that termination reason. |
| PEFT | Parameter-efficient fine-tuning | Training a subset or small addition of parameters; LoRA is one such method. |
| SHA-256 | Secure Hash Algorithm, 256-bit | The hashing algorithm used for artifact integrity checks. |
| UI | User interface | The browser screens through which you select evidence and inspect answers. |
| UUID | Universally unique identifier | A randomly generated identifier used for live cases and jobs. |
| v1 / v2 | Version 1 / Version 2 | Labels for successive datasets, adapters, or experiments; the surrounding name identifies which. |

## 14. Technical terms

| Term | Definition in this walkthrough |
| --- | --- |
| Kubernetes / cluster | Kubernetes manages containerized applications; a cluster is the collection of machines it manages. |
| Node | A machine in the cluster on which pods can run. |
| Namespace | A named scope for resources within a cluster. |
| Pod | A Kubernetes unit containing one or more containers. |
| Container / image | A container is an isolated application execution environment; an image is the packaged software used to create it. |
| Regular / initialization container | A regular container belongs to the application's normal workload; an initialization container performs startup work before regular containers start. |
| Context / kubeconfig | A context selects connection settings; a kubeconfig file stores cluster connection and authentication configuration. |
| `kubectl` | The command-line program used here to request Kubernetes information. |
| Read-only | Collection reads cluster information without changing workload resources. |
| Snapshot / non-atomic | A bounded capture assembled from several requests; its parts are not guaranteed to describe exactly the same instant. |
| Incident / incident ID | An investigation case and its reference, whether or not a failure is established. |
| Observation / observation ID | A piece of captured information and its citation reference within a case. |
| Metadata / details | Information describing the capture or target; `details` is the structured context attached to an observation. |
| Status / readiness | Reported workload state; readiness indicates whether the container is reported ready to serve, without guaranteeing complete application health. |
| Probe | A configured startup, readiness, or liveness check. |
| Event / log | An event records a Kubernetes occurrence; a log contains output emitted by an application/container. |
| Termination / historical evidence | Information about an execution ending; historical evidence refers to a previous execution or state. |
| Restart count / attempt | The number of recorded container restarts and the execution scope used to distinguish current from previous evidence. |
| ConfigMap / Secret | Kubernetes objects holding configuration or sensitive data respectively; their values are excluded from the live capture path. |
| Redaction | Masking sensitive text; the collector's masking is best effort. |
| Backend / worker | The selected answering method and the separate process that runs it. |
| Job / run | The requested execution and its saved execution artifacts; the web workflow links them with a job/run ID. |
| Prompt / `PromptInput` | Instructions plus evidence supplied to the model; `PromptInput` is the strict incident-ID-and-observations data object. |
| Token / tokenizer | A token is a model input/output unit, often part of a word or symbol; the tokenizer converts text to tokens and back. |
| Base model / weights | The pretrained model before project adapters; weights are its learned numerical parameters. |
| Adapter / fine-tuning | A trained addition to the base model; fine-tuning adjusts model parameters for a task. |
| Inference / decoding | Using trained weights to generate an answer; decoding is the process of choosing output tokens. |
| Structured decoding | Restricting generated tokens to a specified output structure and allowed references. |
| Prediction / category / root cause | The proposed answer, its chosen label, and its proposed explanation of the cause; these require evidence review. |
| Abstention / uncertainty | Declining an unsupported diagnosis and indicating uncertainty; neither is a numerical confidence guarantee. |
| Schema / parsing | A schema specifies fields, types, and allowed values; parsing reads generated text as structured JSON. |
| Citation / reference validation | A link to an observation and a check that cited observations and incident identity exist/match. |
| Evidence screen / factual review | An automated minimum-category check and a review of whether individual claims are actually supported. |
| Artifact / provenance / hash | A saved file, its recorded origin/configuration, and a digest used to detect byte changes. A hash does not establish factual truth. |
| Telemetry / latency | Recorded execution measurements and the time an operation takes. |
| Synthetic scenario / view / gold answer | An authored case pattern, a related variant of it, and its supplied expected answer. |
| Frozen dataset / split | A versioned, integrity-checked data release and its training, validation, or test partition. |
| Checkpoint / pinned | Saved model weights at a training stage; pinned means an exact version or artifact identity is specified and checked. |
| Evaluation / accuracy / benchmark | Comparing outputs with expected answers, the fraction counted correct, and a controlled measurement procedure. |
| Generalization / regression | Performance on new cases, and a check for lost performance on previously covered cases. |

## 15. Code and documentation map

| Part of the walkthrough | Implementation or reference |
| --- | --- |
| Live selection, collection, and observation IDs | [web/cluster.py](../src/logmind/web/cluster.py) |
| Input, observation, and prediction definitions | [schemas.py](../src/logmind/schemas.py) |
| Instructions and evidence-only prompt | [prompts.py](../src/logmind/prompts.py) |
| Job creation and saved execution state | [web/jobs.py](../src/logmind/web/jobs.py) |
| Backend loading, execution, assessments, and artifacts | [web/worker.py](../src/logmind/web/worker.py) |
| Local model inference | [local_model.py](../src/logmind/local_model.py) |
| Interactive JSON constraints | [web/structured.py](../src/logmind/web/structured.py) |
| Parsing and structural/reference checks | [evaluation.py](../src/logmind/evaluation.py) |
| Separate application evidence screen | [web/evidence_check.py](../src/logmind/web/evidence_check.py) |
| Rules backend | [rules.py](../src/logmind/rules.py) |
| Full web usage and serving limitations | [WEB_UI.md](WEB_UI.md) |
| Research algorithm and command-line flow | [CODE_FLOW.md](../CODE_FLOW.md) |
| Presentation and delivery notes | [Presentation README](../presentation/README.md) |
