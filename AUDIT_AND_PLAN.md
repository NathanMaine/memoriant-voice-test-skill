# Audit and Remediation Plan: memoriant-voice-test-skill

## 1. Platform Intent and Definition of Good and Successful Completion

A Claude Code (also Codex / Gemini) plugin of four skills and two agents, plus a bundled Python CLI (`src/`, `voice-lab run`), that runs text transcripts of voice utterances through an intent classifier, reports pass / fail / ambiguous, and logs evidence. Primary flow: test set (YAML/JSON) -> `runner/loader.py` -> `runner/runner.py` + classifier -> `report/reporter.py` -> stdout + one JSONL line (`evidence/logger.py`). Skills `inject-noise`, `score-robustness` and `review-evidence` consume the test sets and the log.

- **Core outcome:** the plugin validates and loads; the CLI installs; a test set written as documented runs to a report and exactly one evidence entry; scores move in the same direction as robustness.
- **Reliability and failure semantics:** invalid input exits non-zero with a message; a run that cannot produce a meaningful result says so instead of reporting 0%; the log is append-only.
- **Data, security, boundaries:** YAML is loaded with `safe_load`; input is local files only; no network calls in the bundled code; no secrets written to the log.
- **Operational verification:** `cd src && python -m pytest`, `claude plugin validate .`.

## 2. Baseline Health (before changes)

| Check | Result |
|---|---|
| `python -m pytest` in `src/` (Python 3.13) | 62 passed, 0 failed, 8 errors (`CliRunner(mix_stderr=False)` TypeError) |
| `ruff check` with defaults (no linter is configured in the repo) | 14 findings |
| Typecheck | none configured, not run |
| `claude plugin validate .` | FAILED: `agents: Invalid input` |

## 3. Prioritized Findings

Line numbers refer to the code before this change.

| ID | Severity | Status | Category | Location | Gap / Failure Mode | Proposed Fix | Verification |
|---|---|---|---|---|---|---|---|
| F1 | P0 | COMPLETED | Completion blocker | `.claude-plugin/plugin.json:14` | `"agents": "./agents/"` is rejected by the manifest validator, so the plugin fails validation. | Remove the field; `agents/` is discovered by convention. | `test_contract.py::test_claude_plugin_validate_passes`; validation passes (with warnings, see B3) |
| F2 | P0 | COMPLETED | Completion blocker | `src/pyproject.toml:3` | Build backend `setuptools.backends._legacy:_Backend` does not exist, so the documented `pip install -e ".[dev]"` cannot build. | Use `setuptools.build_meta`. | `test_build_backend_is_importable`; editable install and `voice-lab run` checked in a temporary copy |
| F3 | P1 | COMPLETED | Intent vs. implementation | `src/src/runner/loader.py:84,102-104`; `skills/run-voice-tests/SKILL.md:31-55`; `README.md:75-86` | The documented test-set format (`id`, `expected_intent`, `tags`, no utterance ids) was rejected by the CLI. | Accept it as an alternative format; keep tags in metadata; the native format is unchanged. | `test_documented_test_set_example_loads`, `test_documented_json_example_loads`, `test_native_format_still_requires_utterance_id` |
| F4 | P1 | COMPLETED | Correctness | `skills/score-robustness/SKILL.md:28-29,104`; `README.md:91` | Resilience was written as `clean / noisy`, so worse noisy results scored higher. The example headline (74) did not equal its own components (76.4). | Use the noisy pass rate, as the worked example already did; headline 76; agent wording aligned. | `test_resilience_does_not_reward_worse_noisy_results`, `test_example_score_equals_sum_of_its_components` |
| F5 | P1 | COMPLETED | Documented run fails | `README.md:140-160` | `voice-lab run <file>` lacks the required `--test-set`; `voice-lab list` does not exist; `ANTHROPIC_API_KEY` is never read (code reads `LLM_API_KEY`, and the LLM call is not implemented); log is one entry per run, not per utterance. | Correct the README section. | `test_readme_cli_commands_run`, `test_readme_names_the_env_var_the_code_reads` |
| F6 | P2 | COMPLETED | Verification blind spot | `src/tests/test_cli.py:14` | click 8.2+ removed `mix_stderr`, so all 8 CLI tests errored. Fixed as a prerequisite for verifying the CLI. | Pass the flag only when supported; parse `result.stdout`. | `tests/test_cli.py` (8 passed) |
| B1 | P1 | COMPLETED | Silent failure | `src/src/classifier/rule_based.py:68`; `src/src/cli/main.py:93` | An `expected_label` outside the five built-in keyword sets can never pass; the run reports 0% and exits 0 with no warning (reproduced with `book_flight`). | Warn on stderr, or accept a keyword map in the test set. | `src/tests/test_p1_regressions.py` |
| B2 | P2 | DEFERRED | Evidence integrity | `src/src/cli/main.py:107` | `--note` replaces the classifier name, so the log cannot tell a rule run from an unimplemented-LLM run. | Add `classifier` and `pass_rate` fields. | New CLI test |
| B3 | P2 | DEFERRED | Plugin metadata | `skills/*/SKILL.md:1`; `agents/*.md:1` | No YAML frontmatter; the validator warns that description metadata is missing. | Add `name` / `description` frontmatter. | `claude plugin validate .` |
| B4 | P2 | DEFERRED | Intent vs. implementation | `skills/score-robustness/SKILL.md:49` | Tag-level scoring needs per-utterance `runs/results-<timestamp>.json`, which neither the skills nor the CLI write; CLI reports omit tags. | Write a results file and include tags. | New test |
| B5 | P2 | DEFERRED | Under-specified | `skills/score-robustness/SKILL.md:30-31,111` | No formula maps "low-confidence handling" or the standard deviation to 0-100, so scores are not reproducible. | Define both mappings. | Worked example check |
| B6 | P2 | DEFERRED | Factual doc error | `SECURITY.md:6` | States there is no executable code, but `src/` ships a Python package. | Describe `src/`. | Review |
| B7 | P2 | DEFERRED | Silent failure | `src/src/classifier/llm_adapter.py:65` | With `LLM_API_KEY` set, every utterance is `ambiguous`, exit 0, with no warning. | Warn or exit non-zero. | New CLI test |

## 4. Remediation Batch, Backlog and Open Decisions

**Batch run in this pass:** F1-F5 (F6 as a prerequisite).

**Second pass (P1):** B1 completed. With the rule classifier, an `expected_label` it has no keywords for now prints a warning on stderr and records it in the evidence note. The warning option was chosen as non-breaking: the report, stdout and exit code are unchanged. Accepting a keyword map in the test set remains a possible feature. No open P1 findings.

**Deferred backlog:** B2-B7.

**Open product decisions**

- Evidence schema: the CLI and `src/SPEC.md` write `passes` / `fails`; the skills and `review-evidence` expect `pass` / `fail` / `classifier` / `pass_rate` (`src/src/evidence/logger.py:62`, `skills/review-evidence/SKILL.md:95`). Choosing one changes the log contract.
- Classification rules: the skills describe high / medium / low confidence; the CLI uses numeric confidence and keyword ratios. Which is authoritative is not stated.

**Open questions (not verified)**

- Whether the `/install` command and `codex --enable skills` in `README.md` work as written. There is no marketplace manifest in this repo.

## 5. Post-Remediation Health

| Check | Baseline | Final |
|---|---|---|
| pytest | 62 passed, 8 errors | 86 passed, 0 failed, 0 errors |
| ruff (defaults) | 14 | 15 on the second-pass recheck; none in files that pass changed |
| `claude plugin validate .` | failed | passed with frontmatter warnings |
