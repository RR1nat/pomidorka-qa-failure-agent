---
name: qa-failure-triage
description: "Fetch and analyze GitHub Actions runs, job logs, JUnit XML, Allure artifacts, screenshots, or pasted errors and return an evidence-based QA diagnosis. Use when the user asks why a test or pipeline failed, requests analysis of a run or latest pipeline, or asks whether the cause is product, test, environment, or flaky behavior. This skill is strictly read-only: never rerun workflows or implement fixes."
---

# QA Failure Triage

Fetch test-run evidence when GitHub is available, then turn it into a concise, defensible QA diagnosis. Treat the bundled collector as deterministic preprocessing; the reasoning and response come from Codex.

## Workflow

1. Resolve the target run. Prefer an explicit run URL or ID. Otherwise use the latest completed run in the repository and apply any workflow or branch named by the user. For this user's training project, default to `RR1nat/pomidorka-aqa` only when no other repository is specified.
2. When GitHub access is available, follow [references/github-actions.md](references/github-actions.md) to fetch run metadata, failed jobs and steps, job logs, relevant artifacts, and the automatic successful baseline. Do not ask the user to paste information that the connected GitHub integration can read.
3. Extract JUnit XML, Allure results/report data, application or Docker logs, and screenshots from downloaded artifacts. Run `scripts/collect_evidence.py` against the extracted artifact directory to create a sanitized evidence package.
4. For a failed or cancelled run, compare it with the nearest earlier successful run of the same workflow and branch. If that baseline does not exist, use the nearest later successful run of the same workflow and branch and label it explicitly as a subsequent control run. Never compare another branch or workflow silently.
5. If GitHub access is unavailable, state the precise access problem and analyze any evidence already supplied in the conversation. Never invent missing logs, responses, timings, or history.
6. Classify the failure using [references/analysis-contract.md](references/analysis-contract.md).
7. Answer in Russian unless the user requests another language.

Example collector command:

```powershell
python scripts/collect_evidence.py `
  --suite api `
  --artifact-dir downloaded-run `
  --output test-results/qa-evidence.json
```

## Response Format

Write for a QA engineer, not for a CI platform developer. Start with the answer in plain Russian, then support it with evidence. Translate classifications as `ошибка продукта`, `ошибка теста`, `проблема окружения`, `нестабильный тест`, or `недостаточно данных`; put the machine label in parentheses only when useful.

Use this compact structure:

- **Коротко:** in two or three sentences, say what failed, where it failed, and the most likely reason. Phrase mismatches as, for example, “API вернул 200, а тест ожидал 201”.
- **Где сломалось:** workflow, job, step, and test name when available.
- **Почему:** the localized primary cause and confidence. Clearly mark an inference when it is not directly proven.
- **Сравнение с успешным запуском:** identify the baseline and explain only the differences that help understand this failure.
- **Что проверить QA:** no more than three specific checks, in priority order.
- **Не хватает данных:** include only when missing evidence prevents a reliable conclusion.

Prefer short sentences and familiar QA terminology. Explain an unfamiliar CI, GitHub, Kafka, Docker, JUnit, or Allure term the first time it matters. Reference exact status codes, exceptions, files, and line numbers as supporting evidence, but do not lead with raw logs, JSON, SHA values, internal IDs, or artifact paths. Do not dump the full raw log back to the user unless requested.

## Boundaries

- Work strictly read-only. This boundary cannot be relaxed within this skill.
- Fetching run metadata, logs, and artifacts is authorized by a request to analyze a pipeline. Never rerun workflows, retry tests, cancel or dispatch runs, edit code, weaken assertions, post comments, update issues, or perform any other external mutation, even when the user explicitly asks. Explain the manual action the user could take instead.
- Mask credentials before quoting evidence. The collector handles common token, password, secret, API-key, and Bearer patterns, but inspect other sensitive values too.
- Use `unknown` when the evidence does not justify a stronger classification.
- Classify a failure as `flaky` only when there is historical, retry, timing, ordering, or other nondeterministic evidence.
- Do not treat the final failed assertion alone as the root cause when an earlier setup or service error is visible.
