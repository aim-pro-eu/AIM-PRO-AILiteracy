# Chat 42 handoff — S10c Studio: the apply message of an import does not depend on timing (#177)

Date: 29 December 2026. Base: `main` at `89cf19a`. Agent: codex.
Step: **S10c** of the [prototype roadmap](../prototype-roadmap.md). Issue: [#177](https://github.com/aim-pro-eu/AIM-PRO-AILiteracy/issues/177).
Branch `feat/s10c-studio-the-apply-message`.

## Summary

Implemented and committed the Studio-only guard against applying with an unknown proposal kind. Reproduced #177
before the fix; all local acceptance checks pass: the targeted unit tests, frontend and full baselines, ten delivery
repetitions, and the complete browser suite. No push or PR was performed, as required for this unattended session.

## Baseline verified before any change

- Read `AGENTS.md`, the working protocol and S10c, the harness guide's "For agents", the `aim-task` skill and
  `chat-41.md`. `chat-42.md` did not exist. `./aim status`, `./aim log -n 3`, `./aim show S10c` and
  `git status --short` confirmed the existing claim (codex, chat 42), branch and worktree from the prompt.
  Only the three generated claim files were modified; no implementation was present. No second claim was made.
  `gh pr list --state open` returned no open PR; `gh issue view 177` confirmed the reported race.
- `./aim check baseline` was started before changes. Its first run passed the four quick checks, then was
  interrupted (exit 130) after diagnosing CrewAI's default storage outside the writable worktree. A second run,
  with `CREWAI_STORAGE_DIR="$PWD/var/crewai"` and Node 26.13.1 on `PATH`, passed the four quick checks, the Python
  offline suite (exit 0, 2669 s), client generation, typecheck, build and bundle checks. Its npm tests failed
  with Vitest fork-worker startup timeouts during a period of tool-runtime restarts and slow execution.
  Before editing code, `./aim check baseline:apps` was rerun with the same environment: all five checks passed
  (typecheck 7 s, tests 3 s). Thus every baseline component passed before implementation.
  Logs: ignored `var/s10c-baseline-before.log` and `var/s10c-apps-before.log`.
- Installed this worktree's frontend dependencies with `cd apps && npm ci --ignore-scripts`. The default
  Node 22 reported the repository's Node engine requirement; subsequent verification used the already installed
  `/Users/juridirocco/.nvm/versions/node/v26.13.1/bin` on `PATH`.
- Before implementation, `cd apps && npm run test:browser` passed **24 tests** (1.5 m) with the local synthetic
  Keycloak realm and production APIs over the synthetic seed/worker. The first attempts failed before product
  tests because of CrewAI storage, then Chromium's macOS sandbox launch restriction. The successful run used
  worktree-local storage and an automatically approved unsandboxed Chromium launch.
  Log: ignored `var/s10c-browser-before-unsandboxed.log`.

## What was built

- `5275a91`: committed the existing harness claim without reclaiming the step.
- `fb5c7f8`: added the deterministic regression test in `apps/studio/test/delivery.test.tsx`. It approves an
  import, holds the subsequent candidates read with an explicitly released promise, clicks apply during loading,
  then clicks again once the read completes and expects the import/operator message. The fake Studio API accepts
  queued promises; it still records every request and never uses the network.
- `589b620`: `ProposalPage` keeps the application kind unknown until its teacher view is ready; a recognized
  syllabus keeps its existing generic application behavior. `ApplyStep` disables its button while the kind is
  unknown and associates a plain-language explanation with it through `aria-describedby`. The callback also
  refuses an unknown kind. A loading failure keeps the button disabled and retains the existing reload guidance.
- The tests additionally check no early application request, exactly one eventual application, the missing-policy
  notice after an import, no course-result link for that import, a failed candidates read, and the generic message
  for loaded candidates with no specialized view. Two existing application tests now wait for the control to be
  enabled before exercising retry/conflict behavior.
- Studio only: no API, store, contract, export, metamodel or layout restructuring. Synthetic data only;
  no model call or live run.

## Verification

Commands below use Node 26.13.1. Python checks use the repository's existing
`/Users/juridirocco/development/py-prototype/.venv/bin/python`; browser commands set `ALM_PYTHON` to that path
because this worktree has no `.venv`. `CREWAI_STORAGE_DIR` names the absolute worktree `var/crewai` directory.
Browser runs use project `aim-s10c` of `compose.identity.yml`, with freshly generated throwaway secrets, local
Keycloak, the synthetic seed and `tests.synthetic_worker`. The ignored helper `var/s10c-browser.mjs` forwards
those container secrets to npm without printing them; the commands shown are its npm equivalents.

| Command | Result |
| --- | --- |
| Before fix: `cd apps && npx vitest run --project studio studio/test/delivery.test.tsx -t 'keeps the import message'` | Expected failure, exit 1: the import message was absent and the page showed `Change applied. The context is now at version v3.`; log `var/s10c-race-before.log` |
| After fix: `cd apps && npx vitest run --project studio studio/test/delivery.test.tsx studio/test/review.test.tsx` | 33 passed, exit 0; log `var/s10c-unit-after.log` |
| `./aim check baseline:apps` | All five checks passed, exit 0; log `var/s10c-apps-after.log` |
| `cd apps && npm run test:browser -- e2e/delivery.spec.ts --repeat-each 10` | All ten delivery runs passed; 13 passed including the three sign-ins, exit 0, 34.6 s; log `var/s10c-delivery-repeat.log` |
| `cd apps && npm run test:browser` | 24 passed, exit 0, 1.2 m; log `var/s10c-browser-after.log` |
| `./aim check baseline` after implementation | All checks passed, exit 0: harness selfcheck, contracts, OpenAPI snapshots, evaluation, Python offline suite (504 s), and all five frontend checks; log `var/s10c-baseline-after.log` |
| `./aim selfcheck` and `git diff --check` | Passed after writing the handoff; generated plan files are up to date and there are no whitespace errors |

CI and PR review: **not verified**. The owner explicitly prohibited pushing and opening a PR in this unattended
session, so `./aim pr` and `./aim review` have not been run.

## Findings

Initial environment setup required worktree-local CrewAI storage and unsandboxed Chromium launch. A pre-change
frontend worker-start timeout passed on rerun before editing code. No product finding outside S10c. The temporary
`aim-s10c` Keycloak container and network were removed with `docker compose -p aim-s10c -f compose.identity.yml down`
after the browser checks; pre-existing containers were left running.

## Open decisions

None introduced or resolved by S10c.

## Next step

The owner reviews the committed branch `feat/s10c-studio-the-apply-message` and publishes a focused PR referencing
#177 when ready; then run `./aim review S10c --pr <number> --agent codex` (or use `./aim pr S10c --agent codex` to
publish and register review). S10c remains in progress until publication; no push or PR was performed in this
unattended session.

## Update 2026-12-29 22:37 (codex)

- Done: Completed the Studio-only fix for #177: application waits for a known proposal kind, with an accessible explanation while disabled. The deterministic regression failed before the fix and passes after it; all local acceptance checks pass.
- Next: The owner reviews the committed branch feat/s10c-studio-the-apply-message and publishes a focused PR referencing #177 when ready; then run ./aim review S10c --pr <number> --agent codex (or use ./aim pr S10c --agent codex to publish and register review). No push or PR was performed in this unattended session.
- Verified: 33 targeted unit tests passed; ./aim check baseline:apps passed; delivery.spec.ts --repeat-each 10 passed (13 tests including sign-in); full browser suite passed (24 tests); ./aim check baseline passed all checks, including the Python offline suite (exit 0, 504 s). Synthetic data only, no model call or live run.
- Problems: No product finding outside S10c. Initial environment issues and their successful reruns are documented in the baseline section. CI and PR review remain not verified because this session must not publish.
