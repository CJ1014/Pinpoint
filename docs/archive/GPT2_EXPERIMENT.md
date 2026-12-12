# GPT-2 "v4" local model experiment (archived)

**Status:** archived for research (Halfspace Round 1). Do not resume training.
`scripts/train_v4.py` now refuses training and paid data generation unless you
pass `--archived-ok`. Inspection commands still work.

## What it was

A plan to replace hosted models with a locally fine-tuned GPT-2. The design had
two stages: domain adaptation, then "persona" training on behaviours such as
step-by-step decomposition, verification and honest uncertainty. Confidence was
meant to be measured from token log-probabilities plus verification, not
written into the training text.

| Component | File | Notes |
|---|---|---|
| Config / presets | `pinpoint/llm/config.py` | torch-free; GPT-2 small/medium/large presets |
| Data loading | `pinpoint/llm/data.py` | JSONL reader, dedupe, packing, prompt masking |
| Persona data | `pinpoint/llm/persona.py` | seed examples; two framings (accountability by default, survival for comparison) |
| Training loop | `pinpoint/llm/train.py` | Hugging Face `GPT2LMHeadModel`; hard-coded to GPT-2 |
| Confidence | `pinpoint/llm/confidence.py` | logprob bands (−0.25 / −0.85 / −2.00), **uncalibrated** |
| Inference seam | `pinpoint/llm/provider.py` | OpenAI-shaped responses; hard-coded `GPT2TokenizerFast` |
| CLI | `scripts/train_v4.py` | `corpus`, `persona`, `dump-persona`, `generate`, `collect`, `corpus-stats` |
| Dataset | `training_data/cautious_assistant_1000.jsonl` | 1000 rows, see below |
| Dataset generator | `training_data/generate_cautious_dataset.py` | deterministic (seed 1014); answers are computed, not typed |

## Corrected facts

| Claim that circulated | What is true | How it was checked |
|---|---|---|
| "163M-parameter transformer" | GPT-2 small has **124,439,808** parameters with tied input/output embeddings. 163,037,184 is what you get if the `lm_head` matrix (50257 × 768 = 38,597,376) is counted a second time. That double count is the likely source of "163M". The string "163M" appears nowhere in the repository's history. | Round 1 audit: parameter count from the model class; `git log -S163M` |
| "Trained on 1000 examples" | **Zero** dataset examples were used. The training log showed `0 generated examples`, `steps=3`, `device=cpu`. The few steps that ran used only the built-in seed persona examples. | CJ's own training log, pasted 2026-10 |
| "Llama 2 70B can train on the laptop in about 24h and compares to Claude 2" | False. A 4-bit 70B model needs about 39 GB just for weights, and the RTX 5060 Laptop has about 7.3 GB of usable VRAM. Training it is out of the question. The comparison to Claude 2 was also unfounded. | Round 1 audit §7, Appendix B |
| PyTorch "cu118" build | Wrong for this GPU. The RTX 5060 is Blackwell (sm_120) and needs a CUDA 12.8 or newer build. | PyTorch release notes |

## The silent dataset failure

`training_data/cautious_assistant_1000.jsonl` stores rows as
`{"user": ..., "assistant": ...}`. `pinpoint/llm/data.py:read_jsonl()` reads a
single field, `text` by default, and **silently dropped** every row that didn't
have it. So 1000 rows became 0 examples, and nothing said so.

Fixed in Round 2 (Gate 1): `read_jsonl()` now counts the skipped rows and
prints a warning that lists the keys it did find. This is the only behaviour
change made to the archived code. It does not convert the format. If the
experiment is ever revived, it needs a `{"user","assistant"}` → chat-template
conversion with prompt masking.

## Dataset and licensing

- `cautious_assistant_1000.jsonl`: **synthetic**, produced by
  `generate_cautious_dataset.py`, which was written in this repository (commit
  `bf9c565`). It contains no scraped or third-party text. 839 of the 1000
  answers begin with "Step 1", so the style is very uniform and a model trained
  on it would likely overfit to that template.
- The persona generator (`scripts/train_v4.py generate`) calls the Anthropic
  API, which is paid. It was never run successfully: the first key was invalid
  and the second account had no credit. **Both pasted keys should be revoked.**
- GPT-2 weights: OpenAI's GPT-2 release under its modified MIT licence, downloaded
  from Hugging Face at train time. No weights or checkpoints were ever committed.
  None exist in the repo or in the cloud workspace, so there are no checkpoints
  to preserve.

## Evaluation results

There are none. No checkpoint was produced from real data, so there is nothing
to evaluate. The unit tests in `tests/test_llm.py` cover config, data, persona
and confidence logic. One test is skipped because it needs a checkpoint.

## Known failures and lessons

1. **Wrong tool for the goal.** A 124M model can't do multi-step planning or
   reliable tool use. Training fixes style, not capability. The intelligence
   goal is better served by open-weight 7–8B models used through a kernel that
   owns the state.
2. **Silent data loss.** A loader that drops rows without saying so turned a
   whole dataset into nothing. Loaders must report their skip counts.
3. **Advice was not checked.** Llama-2 presets were added and promoted without
   checking the gated download, tokenizer, model class or memory budget.
4. **Uncalibrated confidence.** The logprob bands were never fitted against
   held-out accuracy, so their labels are not evidence of anything.

## Llama 2 presets

Commit `0f3d87a` added `llama2-13b` and `llama2-70b` presets that could never
work: the Meta repositories are gated (401), training and inference are
hard-coded to GPT-2 classes, the vocab and tokenizer don't match, and 70B is far
beyond the laptop. They were removed in Round 2 with `git revert` of that commit,
so the implementation stays in history:

```bash
git show 0f3d87a -- pinpoint/llm/config.py
```

## Reproducing (research only)

```bash
pip install torch transformers            # CUDA 12.8+ build for the RTX 5060
python scripts/train_v4.py dump-persona   # allowed: inspection only
python scripts/train_v4.py --archived-ok persona --framing accountability
```

The near-term model direction is different: existing open-weight models,
benchmarked on reasoning, tool use, structured output, latency and memory, and
adapted with LoRA/QLoRA only if the measurements justify it. See the Round 2
architecture document.
