# Analysis contract

## Classifications

- `product`: observed behavior contradicts the expected product contract and the test setup is credible.
- `test`: the assertion, test data, synchronization, cleanup, selector, or test implementation is probably incorrect.
- `environment`: infrastructure, dependency, configuration, availability, permissions, or resource failure prevented a valid product check.
- `flaky`: evidence shows nondeterministic behavior, such as retry-only success, intermittent timing, order dependence, or unstable external data.
- `unknown`: evidence is insufficient or supports several explanations equally.

## Confidence

- `high`: direct evidence identifies the cause or rules out realistic alternatives.
- `medium`: evidence strongly suggests a cause but one important confirmation is missing.
- `low`: the conclusion is a weak hypothesis or multiple causes remain plausible.

## Evidence rules

Keep observations and inferences separate. A failed assertion proves only the actual-versus-expected mismatch; it does not by itself prove whether the product or test is wrong. Prefer the earliest causal error over downstream failures. If logs conflict, mention the conflict rather than silently choosing one source.

Use the successful baseline as comparative evidence, not as the expected contract by itself. A passing baseline can show what changed, but it does not make every new behavior a product defect. When the same SHA and effective environment produce both failure and success, record the inconsistency and look for timing, ordering, retries, or external data before selecting `flaky`. When only the test expectation changes while the observed product response remains stable, prefer `test` if no product requirement supports the changed expectation.

Recommended checks must reduce uncertainty. Avoid generic advice such as "check the logs" when a specific log, request, response, container, offset, or configuration can be named.
