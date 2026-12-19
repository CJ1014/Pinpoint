# Independent evaluation repository (staging copy)

Approved: a **private evaluation repository under CJ's exclusive write control**. These files are staged here for review. They move there once CJ has created it, and the copy here is then deleted.

## Why a separate repository

The system that proposes changes (PinPoint development, including Claude) must never be the only judge of them. The evaluator, the sealed held-out sets and the acceptance criteria therefore live where the proposer can neither write nor read. The PinPoint repository never contains the sealed sets.

## CJ: one-time setup (about 5 minutes)

1. On GitHub: **New repository** → owner `CJ1014` → name e.g. `pinpoint-eval` → **Private** → create.
2. Do **not** add collaborators, deploy keys or app access for it. Do not grant Claude access to it.
3. On the laptop:
   ```powershell
   cd C:\Users\cjand\OneDrive\Desktop
   git clone https://github.com/CJ1014/pinpoint-eval
   Copy-Item -Recurse pinpoint\evaluation\* pinpoint-eval\
   cd pinpoint-eval; git add .; git commit -m "evaluator v1"; git push
   ```
4. Tell Claude it's done. Claude then removes `evaluation/` from the PinPoint repository, apart from a pointer.

## Sealed held-out sets

Each sealed set is a folder with:
- `profile.json`: a scenario profile;
- `config.json`: seeds, arms and model profiles;
- `criteria.json`: the acceptance tests, written *before* the candidate exists.

**Who writes them.** A sealed set written by the proposer is not independent. New sets should come from CJ, or from a separate agent session that has no access to the PinPoint code and works only from a description of the event categories. The included `examples/retired_heldout_v3` is an **already used** set, kept only as a worked example.

## Running it

```powershell
python pinpoint-eval\evaluator.py --repo pinpoint --candidate <commit> --base <commit> --sealed pinpoint-eval\sealed\<set> --out scorecards\<name>
```

The evaluator works in a throwaway directory and never modifies the PinPoint checkout. It writes `scorecard.md` and `scorecard.json`, which include sha256 hashes of every sealed input.

Its output is a **recommendation to CJ**: it never merges or deploys anything.
