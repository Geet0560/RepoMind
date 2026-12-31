# RepoMind benchmark

10 questions on 5 Python repositories, pinned to commits. Ground truth is in [dataset.json](dataset.json), grades in [grades.json](grades.json), raw outputs in [results/](results/).

Baseline is commit `269195b`. Both runs use `openai/gpt-oss-20b`.

## Results

| Measure | Before | After |
|---|---|---|
| Correct verdict | 2 / 10 | 10 / 10 |
| Required facts stated | 13.5 / 32 (42%) | 28 / 32 (88%) |
| Required source lines shown to the model | 33% | 97% |
| Required line ranges mostly covered | 46% | 92% |
| Rank of first relevant source (MRR) | 0.53 | 0.70 |
| Answers containing a false claim | 1 | 2 |

| # | Repository | Question type | Verdict before → after | Facts before → after |
|---|---|---|---|---|
| Q1 | requests | behaviour | correct → correct | 2 → 3 of 3 |
| Q2 | requests | default value | wrong → correct | 2 → 3 of 3 |
| Q3 | microblog | cross-file flow | wrong → correct | 1 → 4 of 4 |
| Q4 | microblog | absent feature | wrong → correct | 1.5 → 2 of 2 |
| Q5 | fastapi-realworld | authorization | wrong → correct | 0.5 → 3 of 3 |
| Q6 | fastapi-realworld | security | wrong → correct | 1.5 → 3 of 4 |
| Q7 | itsdangerous | why | wrong → correct | 1 → 4 of 4 |
| Q8 | itsdangerous | feature exists | correct → correct | 3 → 3 of 3 |
| Q9 | PDF-QA-RAG | absent feature | wrong → correct | 1 → 3 of 3 |
| Q10 | PDF-QA-RAG | performance bug | wrong → label only | 0 → 0 of 3 |

Q10 shows why the verdict alone is not enough: it is marked `confirmed`, but the explanation is wrong. All the required code reached the model, so this is a reasoning failure.

## Retrieval ablation (no LLM)

| Configuration | Required lines | MRR |
|---|---|---|
| Before | 33% | 0.53 |
| After, keyword search and graph | 89% | 0.57 |
| After, keyword and semantic search and graph | 97–98% | 0.70 |

## How far to trust this

- **The scores are optimistic.** The improvements were designed after studying the baseline failures on these same 10 questions. There is no held-out set.
- **One grader, not independent.** The assistant that built the engine wrote the ground truth and graded the answers.
- **Small sample, one run each.** A single question moves the verdict score by 10 points, and model output varies between runs.

For a number worth publishing, add 20 or more new questions that played no part in the design and have someone else grade them.

## Reproduce

```powershell
python -m evaluation.run --label after            # 10 LLM calls, about 7 minutes on a free tier
python -m evaluation.run --label retrieval --no-llm
```

The runner clones the repositories into `data/benchmark/` and never executes their code.
