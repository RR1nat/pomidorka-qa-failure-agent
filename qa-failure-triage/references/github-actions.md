# GitHub Actions evidence retrieval

Use this workflow only when the user asks to inspect a GitHub Actions run or latest pipeline.

## Select the run

1. If the user supplies a run URL or ID, use that exact run.
2. Otherwise list recent workflow runs for the requested repository and select the latest completed run, respecting any workflow, branch, pull request, or commit constraint stated by the user.
3. If the user only says "мой пайплайн" or "последний запуск" in the established training context, use `RR1nat/pomidorka-aqa`.
4. Report the selected repository, workflow, run ID, branch, commit, event, conclusion, and URL before the diagnosis.

Use GitHub read tools. A repository workflow-runs API URL may be used through the generic GitHub fetch tool when a dedicated listing tool is unavailable.

## Gather evidence

1. Fetch the run's jobs.
2. For every failed or cancelled job, fetch its steps and decoded job log. Include a successful dependency job only when it helps explain the failure.
3. List the run artifacts. Download artifacts whose names or contents indicate JUnit, test results, Allure, Playwright, screenshots, traces, or application logs.
4. Extract artifact ZIPs into a temporary directory dedicated to the run. Do not mix artifacts from different runs.
5. Run `scripts/collect_evidence.py --artifact-dir <directory> --output <context.json>`.
6. Inspect screenshots or traces only when they belong to the failed test and add evidence not already present in text.

For Allure, prefer raw `allure-results/*-result.json`. If only a generated report exists, use `widgets/summary.json` and failed cases under `data/test-cases/`. Do not infer the current run from an old local report served on `localhost`.

## Compare with a successful baseline

Do this automatically for every failed or cancelled target run.

1. List completed runs for the target run's exact workflow and branch.
2. Select the nearest earlier run whose conclusion is `success`. This is the primary baseline.
3. If there is no earlier success, select the nearest later successful run of the same workflow and branch and call it a **subsequent control run**.
4. If neither exists, report that there is no valid baseline. Do not silently substitute another branch or workflow.
5. Record the baseline run number, ID, URL, branch, head SHA, event, and timestamps.
6. Compare the target and baseline using only evidence relevant to the failure:
   - whether the same test passed, failed, or was absent;
   - commit range and changed files, especially tests, fixtures, workflow YAML, dependency files, application code, and configuration;
   - job and failed-step names, runner image, tool versions, services, environment settings, and artifact availability;
   - response values, exception text, timings, screenshots, and logs for the affected test.

Use the repository compare endpoint or commit/file data when the SHAs differ. If the SHA is the same and a retry or later run succeeds without a relevant configuration change, treat that as evidence for nondeterminism, not automatic proof of flakiness. If the only relevant change is an expected value or other test code and the product response is stable, this supports a `test` classification. A product-code change alone does not prove a `product` defect; confirm it against the expected contract.

Keep artifacts from the target and baseline in separate temporary directories. Do not merge their JUnit or Allure files before comparing them.

## Access failures

If the repository or Actions endpoint returns 404 while the repository is known to exist, treat missing GitHub App repository access as the leading access problem. Do not claim that the run or repository does not exist until access is confirmed. Ask the user to grant the connected GitHub integration access to the repository, then retry once.

## Safety

This retrieval workflow is strictly read-only. Never call rerun, retry, cancel, dispatch, comment, issue-update, file-write, or merge tools, even when the user explicitly asks. Do not open an approval request for such an action. Explain what the user could do manually instead.
