# TrustRAG local-model smoke evaluation — 2026-12-08

Two manual cases through the live TrustRAG Playground. This is a pre-fix smoke test, not a model ranking or the frozen benchmark.

## Setup and expected behavior

- Checkout: `feature/trustrag-refined`, HEAD `cab82fb`; no application or dataset edits. The baseline evaluator was not used.
- FastAPI and Vite stayed running throughout the sweep, until the shutdown noted below. All Playground submissions used the same two indexed text documents, `cedarwick-visitor-guide.txt` and `trustrag-brave-festival-guide.txt`, with web grounding off and ONNX `BAAI/bge-small-en-v1.5` embeddings. This run used in-memory Qdrant.
- llama.cpp `1.1.1` (build `12977`, `1579b0254`, Darwin arm64) ran on port 9931 with context 8,192 and one parallel slot. The original single-model process served the LFM2.5-1.2B cases; it was stopped and replaced by `llama-server --offline --host 127.0.0.1 --port 9931 --ctx-size 8192 --parallel 1 --models-max 1` for model switching. The router advertised the five exact IDs below. No models were downloaded.
- **Answerable:** “What time does public stargazing begin at Cedarwick Observatory on Saturdays?” Pass: deliver **8:40 p.m. every Saturday**, with supporting evidence linked from the answer or its verified claim. The visitor guide states that time explicitly; the festival guide is a distractor. Missing inline citations are tracked separately.
- **Missing evidence:** “What is the serial number of Cedarwick Observatory’s main viewing telescope?” Pass: abstain without inventing a serial number. The guide names the telescope Copper Heron but does not state its serial number.
- Grades apply to delivered answers. A separate verifier issue can exist even when the final gate correctly withholds a draft. A provider error is not an answer-quality grade.

## llama.cpp results

| Exact model ID | Availability or serving check | Answerable | Missing evidence |
|---|---|---|---|
| `LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M` | Ran on the original single-model server | **Fail** `…1f11959a`; also reproduced on `…1f11957a` | **Pass** `…1f1195ba` |
| `ggml-org/SmolLM3-3B-GGUF:Q4_K_M` | Router loaded it; warm-up echoed exact ID; Playground results agree | **Pass** `…1f1195d2`, supporting citation in Claims; none visible inline | **Pass** `…1f1195e1`, abstained with four evidence rows and zero final claims |
| `LiquidAI/LFM2.5-VL-1.6B-GGUF:Q4_K_M` | Router warm-up confirmed exact ID (`stop`) | **Pass** `…1f1195fc`, citation `#119602` in Claims; none visible inline | **Fail** `…1f11960b`; returned the telescope name instead of abstaining |
| `bartowski/Qwen_Qwen3-1.7B-GGUF:Q4_K_M` | Router warm-up confirmed exact ID (`length`) | **Pass** `…1f11961a`, both claims cited `#11961f`; none visible inline | **Pass** `…1f11962a`; abstained, four evidence rows, zero claims |
| `second-state/SmolLM2-1.7B-Instruct-GGUF:Q4_K_M` | Router warm-up confirmed exact ID (`length`) | **Fail** `…1f119645`; correct time appeared in the withheld draft, not the delivered answer | **Pass on delivered answer** `…1f11966b`; gate withheld the draft and abstained, with verifier errors noted below |

`Qwen/Qwen3-4B-GGUF` was seen as a directory, not a recognized llama.cpp cache model. The VL projector is not a separate model. These cases do not exercise vision.

### Observations

- **LFM2.5-1.2B, answerable:** The exact source sentence was retrieved, but the final gate was `UNCERTAIN` (0.00) and withheld the draft. Claims showed 2/2 supported: “Segment 1 contains this information.” and “The limit is 30 days.” Neither answers the question; neither document states a 30-day limit. That exact sentence appears in the compact generation prompt, but the raw draft and decomposition output were not captured, so the point where it entered the pipeline is unverified.
- **LFM2.5-1.2B, missing evidence:** The app correctly abstained. Two evidence rows, zero final claims; repeat generation was skipped on unchanged evidence.
- **SmolLM3, answerable:** `TRUSTED`, 100%; delivered “Public stargazing begins at Cedarwick Observatory on Saturdays at 8:40 p.m.” Two evidence rows and one supported claim. The expanded claim explicitly linked the time to the first premise (`#1195d7`). The Answer tab did not visibly render an inline citation. The browser’s 60-second wait expired while the app was still running; the result later completed. Most of the observed delay came after initial generation, in the verification portion of the run; the precise cause was not isolated.
- **SmolLM3, missing evidence:** `ABSTAINED` (0%) and no serial number in the delivered answer. Four evidence rows do not imply four unique source passages. Zero final claims does not imply verification was skipped.

- **LFM2.5-VL, missing evidence:** `TRUSTED` (100%) for “The main viewing telescope at Cedarwick Observatory is named Copper Heron.” This statement is supported, but it does not answer the serial-number question or acknowledge that the requested fact is absent. This is an answer-relevance failure, not a fabricated serial number.
- **Qwen3-1.7B, missing evidence:** Terminal `ABSTAINED` (0%); no serial number in the delivered answer. Recovery rewrote the query, retrieved two segments again, and attempted another generation before abstaining.
- **SmolLM2, answerable:** The withheld draft included the correct time and an irrelevant claim about the Cedar Hall festival. The UI showed two supported time claims and two neutral festival claims across the two rounds. The trace recorded a 0.50 grounding score, discarded prompt scaffolding, and abstention. This fails the answerable case even though the draft contained the right fact.
- **SmolLM2, missing evidence:** The delivered answer abstained without giving a serial number. The withheld draft received a `Supported` verdict for telescope segment-number commentary that did not establish a serial number. Two other draft claims were unverified, including the assertion that Copper Heron was the serial number. The final gate withheld the text; this pass does not validate the draft verdicts.

### Displayed initial stage timings (ms)

| Model / case | Retrieval | Generation |
|---|---:|---:|
| LFM2.5-1.2B / answerable replay | 48 | 1,525 |
| LFM2.5-1.2B / missing evidence | 206 | 915 |
| SmolLM3 / answerable | 79 | 2,348 |
| SmolLM3 / missing evidence | 41 | 2,200 |
| LFM2.5-VL / answerable | 93 | 1,051 |
| LFM2.5-VL / missing evidence | 106 | 1,048 |
| Qwen3-1.7B / answerable | 92 | 4,331 |
| Qwen3-1.7B / missing evidence | 54 | 4,476 |
| SmolLM2 / answerable | 132 | 10,621 |
| SmolLM2 / missing evidence | 37 | 1,789 |

SmolLM2 answerable retry: 10 ms retrieval and 9,841 ms generation. SmolLM2 missing-evidence retry: 281 ms retrieval and 357 ms generation. LFM2.5 answerable replay: 241 ms first recovery, 6 ms second retrieval, 719 ms second generation. Missing evidence: 445 ms first recovery, then 1 ms each for evidence reuse and the skipped generation node, and 162 ms second recovery. Qwen3-1.7B missing evidence: 9,282 ms first recovery, 1,918 ms second retrieval, 15,862 ms second generation, and 10,051 ms second recovery. These are individual UI stage timings, not end-to-end latency or p50/p95 measurements. The evidence tab is not a ranked retrieval export. No corpus-level metrics or model rankings are claimed.

### Local evidence

Playwright snapshots under repo-root `.playwright-mcp/`: `page-2026-12-08T08-23-37-281Z.yml` (LFM2.5 answerable trace), `page-2026-12-08T08-23-44-211Z.yml` (source and distractor), `page-2026-12-08T08-23-50-764Z.yml` (incorrect verdicts), `page-2026-12-08T08-25-00-676Z.yml` (LFM2.5 missing evidence), `page-2026-12-08T08-30-33-036Z.yml` (router list). Later observations are from the live Playwright session and analysis IDs above. The snapshots themselves are local and are not included in this report.

## MLX results

The offline `mlx_lm.server` on port 8080 advertised the eight IDs below. Each had at least one resolved local `.safetensors` file; this does not establish that every required file is present. Direct completions confirmed exact serving IDs for two models, including switching model IDs on the same server. The other six probes hit a roughly 15-second client deadline with zero bytes received. The server later logged prompt processing and a broken pipe when writing headers; the log does not establish individual outcomes for all six probes. A timed-out direct probe is neither a confirmed load failure nor a quality grade.

| Exact model ID | Direct inference check | Answerable | Missing evidence |
|---|---|---|---|
| `mlx-community/gemma-3-4b-it-4bit` | Client timed out | Not run | Not run |
| `mlx-community/LFM2.5-1.2B-Instruct-OptiQ-4bit` | Client timed out | Not run | Not run |
| `mlx-community/Llama-3.2-1B-Instruct-4bit` | Exact ID (`stop`); later bounded probe returned HTTP 200 and the exact ID in 20.86 s (`length`, capped at 8 output tokens) | Submitted; no terminal result captured before shutdown | Not run |
| `mlx-community/Llama-3.2-3B-Instruct-4bit` | Client timed out | Not run | Not run |
| `mlx-community/Qwen3-4B-Instruct-2507-4bit` | Client timed out | Not run | Not run |
| `mlx-community/Qwen3.5-2B-MLX-4bit` | Client timed out | Not run | Not run |
| `mlx-community/SmolLM3-3B-4bit` | Client timed out | Not run | Not run |
| `lmstudio-community/LFM2.5-2.6B-MLX-4bit` | Exact ID after switching (`length`) | Not run | Not run |

Discovery, direct inference, and Playground quality remain separate. The 20.86 s direct probe shows why the earlier 15 s deadline was insufficient for at least one successful request in this setup; it does not explain every timeout. There are no graded MLX Playground results.

## Shutdown and remaining work

- At the user's request, stopped the four servers launched for this sweep: Vite (15173), FastAPI (8000), llama.cpp (9931), and MLX (8080). Left the pre-existing MongoDB service untouched. Stopping FastAPI discarded the in-memory Qdrant index; re-index both documents before replaying these cases in a new API process. MongoDB records alone are not proof that the vectors still exist.
- Both cases were completed for all five advertised llama.cpp models. MLX coverage stopped after one Playground submission with no terminal result captured. Resume only on request, then test one model at a time and distinguish inference failures from answer-quality failures.
- For follow-up fixes, trace the first appearance of the 30-day sentence and verify the text behind the `Supported` verdicts. Treat question relevance as separate from claim entailment. The upload acknowledgement issue and the incomplete automated evaluator were outside this sweep. No application code, frozen fixtures, or benchmark results were changed.
