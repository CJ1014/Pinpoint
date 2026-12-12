# E00 and E01 on CJ's laptop — instructions

Status: **instructions only. Nothing here has been run on the target machine.** No model
recommendation is made until these measurements exist.

Machine: GIGABYTE AERO X16, Ryzen AI 7 350, RTX 5060 Laptop GPU (8 GB), 32 GB RAM, Windows 11
Home, PowerShell, Python 3.14.

Compute rule: **at most 1 GPU-hour per pilot, and never unattended.** Stay at the laptop. Plug it in.
Do not run anything else heavy at the same time.

## 0. Before you start (about 5 minutes, no GPU)

```powershell
cd C:\Users\cjand\OneDrive\Desktop\pinpoint
git pull
python -m pytest tests/test_research_harness.py tests/test_e00_bench.py -q
ollama --version
ollama list
nvidia-smi
```

All tests should pass. Write down `nvidia-smi`'s idle temperature.

## 1. Choose and pull models (your decision; uses disk, not GPU time)

These are suggestions to *measure*, not recommendations. Each is a 3–8B model at 4-bit
quantisation. Check the exact tag names on ollama.com first, because tags change.

```powershell
ollama pull qwen2.5:7b-instruct-q4_K_M
ollama pull llama3.1:8b-instruct-q4_K_M
ollama pull qwen2.5:3b-instruct-q4_K_M
```

About 4–5 GB each. Skip any you do not want on your disk.

## 2. E00 benchmark (budget: 45 model-minutes in total)

```powershell
python -m research.e00_bench --models qwen2.5:7b-instruct-q4_K_M llama3.1:8b-instruct-q4_K_M qwen2.5:3b-instruct-q4_K_M --budget-minutes 45 --gpu-probe
```

- To pause, create the file `PAUSE` in the output folder that it prints. Delete the file to continue.
- To stop, create `STOP` or press Ctrl+C. Results so far are kept.
- To resume, run the same command again. Calls that already finished are skipped.
- Output goes to `output\research\e00\e00_bench-<hash>\summary.md` and `results.jsonl`.

It measures, per model: cold load time, how much of the model sits in VRAM vs RAM, time to first
token, tokens per second, JSON validity (100 calls), tool choice (8), short reasoning (8), finding
a fact in long text (4 lengths), the E01 decision task (4), determinism, errors, peak GPU
temperature, and slowdown over time (throttle ratio).

## 3. E01 pilot with a real model (budget: 50 model-minutes)

Use the best *eligible* model from E00. Eligible means JSON validity ≥ 98%, fully on the GPU,
≥ 15 tokens/s and no errors.

```powershell
python -m research.e01 --config e01_ollama_v1 --model <model-from-E00> --max-model-minutes 50 --gpu-probe
```

This is 10 seeds × 150 events. With shared answers it is about 1,300 model calls in total, at
roughly 0.5–2 s each, so 10–45 minutes. The budget stops it at 50 minutes in any case, and
re-running resumes.

## 4. Send back

- `output\research\e00\...\summary.md` and `summary.json`
- `output\research\e01\...\summary.md` and `summary.json`
- the output of `python scripts/validate_windows.py` (see `WINDOWS_VALIDATION.md`)

Do not send `answers-*.jsonl` or `events.jsonl` unless asked. They do not hold personal data,
but they are large.
