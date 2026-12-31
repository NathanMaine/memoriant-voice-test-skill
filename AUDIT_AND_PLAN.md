# Audit and Remediation Plan: memoriant-voice-test-skill

## 1. Platform Intent and Definition of Good and Successful Completion

A Claude Code (also Codex CLI and Gemini CLI) plugin of four skills and two agents, plus a bundled Python CLI (`src/`, `voice-lab run`). It runs text transcripts of voice utterances through an intent classifier, reports pass / fail / ambiguous, and logs evidence. Primary flow: test set (YAML or JSON) -> `runner/loader.py` -> `runner/runner.py` and a classifier -> `report/reporter.py` -> stdout and one JSONL line (`evidence/logger.py`). The `inject-noise`, `score-robustness` and `review-evidence` skills consume the test sets and the log.

- **Core outcome:** the skills load on each platform the README names; the CLI installs; a test set written as documented runs to a report and one evidence entry; the data the robustness score needs is saved; scores move in the same direction as robustness.
- **Reliability and failure semantics:** invalid input exits non-zero with a message; a run that cannot produce a meaningful result says so instead of reporting 0% as if it were real; the evidence log is append-only.
- **Data, security, boundaries:** YAML is loaded with `safe_load`; input is local files only; the bundled code makes no network calls and writes no secrets; the security policy describes what the repository really contains.
- **Operational verification:** `cd src && python -m pytest`, `claude plugin validate .`.

## 2. Baseline Health (commit d1a3547, clean tree)

Run on a `git archive` copy, Python 3.13, so no caches land in the working tree.

| Check | Result |
|---|---|
| `python -m pytest` in `src/` | `85 passed, 1 skipped` (the skip: `setuptools` not installed in the test environment) |
| `ruff check` with defaults (the repo configures no linter) | `Found 14 errors` (13 unused imports, 1 `RUF023`) |
| Typecheck | none configured, not run |
| `claude plugin validate .` | passed with 6 warnings (no frontmatter in 4 skills and 2 agents) |

## 3. Prioritized Findings

F1-F6 and B1 come from earlier passes. Line numbers for F7-F16 refer to commit d1a3547.

| ID | Severity | Status | Category | Location | Gap / Failure Mode | Proposed Fix | Verification Method |
|---|---|---|---|---|---|---|---|
| F1 | P0 | COMPLETED (earlier) | Completion blocker | `.claude-plugin/plugin.json` | Invalid `agents` field failed plugin validation. | Removed. | `test_claude_plugin_validate_passes` |
| F2 | P0 | COMPLETED (earlier) | Completion blocker | `src/pyproject.toml:3` | Nonexistent build backend blocked `pip install`. | `setuptools.build_meta`. | `test_build_backend_is_importable` |
| F3 | P1 | COMPLETED (earlier) | Intent vs. implementation | `src/src/runner/loader.py` | The documented test-set format was rejected. | Accepted as an alternative format. | `test_contract.py` |
| F4 | P1 | COMPLETED (earlier) | Correctness | `skills/score-robustness/SKILL.md` | Worse noisy results scored higher. | Use the noisy pass rate. | `test_contract.py` |
| F5 | P1 | COMPLETED (earlier) | Documented run fails | `README.md` | Documented CLI commands did not run. | README corrected. | `test_readme_cli_commands_run` |
| F6 | P2 | COMPLETED (earlier) | Verification blind spot | `src/tests/test_cli.py` | CLI tests errored on click 8.2+. | Version-safe runner. | `test_cli.py` |
| B1 | P1 | COMPLETED (earlier) | Silent failure | `src/src/cli/main.py` | An unknown `expected_label` reported 0% with no warning. | Warn and mark the evidence note. | `test_p1_regressions.py` |
| F7 | P1 | COMPLETED | Completion blocker | `skills/*/SKILL.md:1`, `agents/*.md:1` | No YAML frontmatter. Codex CLI (`skills/src/parser.rs`) requires frontmatter with a `description`, and Gemini CLI (`skillLoader.ts`) requires `name` and `description`; both skip files without them, so neither loads any skill. Claude Code loads them but warns. (Was B3, P2.) | Add frontmatter. | Frontmatter added to 4 skills and 2 agents; `claude plugin validate .` now passes with no warnings. `test_skill_has_name_and_description`, `test_agent_has_name_and_description` |
| F8 | P1 | COMPLETED | Documented run fails | `README.md`, `AGENTS.md` (`codex --enable skills`) | Current Codex has no `skills` feature key, and `--enable` with an unknown key exits with `Unknown feature flag` (`codex-rs/cli/src/main.rs`, `features/src/lib.rs`). Read from source; Codex was not run. | Remove the line. | Line removed from both files. `test_docs_do_not_enable_a_nonexistent_codex_feature` |
| F9 | P1 | COMPLETED | Intent vs. implementation | `skills/score-robustness/SKILL.md:47-49`, `skills/run-voice-tests/SKILL.md:117-133`, `src/src/runner/runner.py:55-65` | Noise and disfluency resilience (55% of the score) need tagged per-utterance results in `runs/results-<timestamp>.json`. Neither the CLI nor the skills write that file, and CLI reports drop tags. (Was B4, P2.) | Carry tags into results; CLI and skill write the file. | Tags flow into reports; each CLI run writes `results-<timestamp>.json`; the run skill and agent now say to. `test_json_report_carries_tags`, `test_each_run_saves_a_results_file_beside_the_log` |
| F10 | P1 | COMPLETED | Silent failure | `src/src/classifier/llm_adapter.py:61-66`, `src/src/cli/main.py:89-106` | With `LLM_API_KEY` set, every utterance is `ambiguous`, the run reports 0%, exits 0, prints no warning and logs a normal entry. (Was B7, P2; same failure class as B1.) | Warn on stderr and mark the evidence note. | Stderr warning and evidence-note marker; stdout and exit code unchanged. `test_llm_scaffold_warns_and_marks_the_evidence` |
| F11 | P1 | COMPLETED | Security boundary doc | `SECURITY.md:5-13,30-41` | States there is no executable code and no Python packages, but `src/` ships a Python CLI. An auditor following it would skip the code. (Was B6, P2.) | Describe `src/` accurately. | Security policy now describes `src/`, what it reads and writes; the unused `governance-graph/` claim is gone. `test_security_policy_describes_the_bundled_code` |
| F16 | P1 | COMPLETED | Documented run does nothing | `src/README.md:37-57`, `src/src/cli/main.py` | Every documented `python -m src.cli.main` command exited 0 with no report and no log entry: there was no `__main__` guard. Found by the independent recheck. | Add the guard. | `test_documented_module_command_runs` |
| F17 | P1 | COMPLETED | Documented run fails | `skills/run-voice-tests/SKILL.md` | The skill rejected all four bundled test sets, which use `test_set_id` / `expected_label`. Reproduced in a live run. | Accept both sets of field names, as the CLI does. | `test_skill_parity.py`; live run |
| F18 | P1 | COMPLETED | Intent vs. implementation | `skills/run-voice-tests/SKILL.md`, `agents/voice-test-runner-agent.md` | Skills, agent and CLI each had their own pass/fail rule. On the same 54 utterances the skill passed 16.7% and the CLI 79.6%. | Skills follow the CLI rule; the agent defers to the skill. | `test_skill_parity.py`; live run |
| B2 | P2 | DEFERRED | Evidence integrity | `src/src/cli/main.py:120` | `--note` replaces `classifier=...` in the evidence note. | Add `classifier` and `pass_rate` fields to the log. | New CLI test |
| B5 | P2 | DEFERRED | Under-specified | `skills/score-robustness/SKILL.md:30-31` | No formula maps "low-confidence handling" or the standard deviation to 0-100, and no rule covers a missing tag, so scores are not reproducible. In the recorded demo run, consistency was left out for lack of history, capping the score at 90. | Product decision. | Worked example check |
| F12 | P2 | DEFERRED | Error handling | `src/src/runner/loader.py:46` | A non-UTF-8 test set ends in a `UnicodeDecodeError` traceback (reproduced). | Raise `LoaderError`. | New loader test |
| F13 | P3 | DEFERRED | Validation | `src/src/runner/loader.py:137` | An empty `expected_label:` becomes the string `None` (reproduced; the B1 warning does fire). | Reject empty values. | New loader test |
| F14 | P3 | DEFERRED | Validation | `src/src/runner/loader.py:107-124` | Duplicate utterance ids are accepted (reproduced). | Reject duplicates. | New loader test |
| F15 | P3 | DEFERRED | Doc error and lint | `src/README.md:18`; `src/tests/*` (11 findings), `src/src/` (3) | Says Python 3.8+ while `pyproject.toml` requires 3.10; 14 ruff findings. | Edit; `ruff check --fix`. | ruff |

## 4. Remediation Batch, Backlog and Open Decisions

**Batch for this pass:** F7, F8, F9, F10, F11, then F16. All completed, with tests in `src/tests/test_audit_fixes.py`. No open P0 or P1 findings.

**Deferred backlog:** B2, B5, F12-F15.

**Fixed after the independent recheck:** F16; a regression in the first F9 change (a results file that could not be written crashed a run already logged); the F10 warning now stops once the adapter sets `implemented = True`; the skill results format gained `confidence`; pruning now removes saved results; `.gitignore` covers results files; `SECURITY.md` no longer says skill data is processed locally.

Next steps and the platform plan are in [ROADMAP.md](ROADMAP.md).

**Open product decisions**

- Evidence schema: the CLI and `src/SPEC.md` write `passes` / `fails`; the skills and `review-evidence` expect `pass` / `fail` / `classifier` / `pass_rate`. Choosing one changes the log contract.
- In the CLI, a wrong label with confidence below 0.5 counts as `ambiguous`, not `fail` (`src/src/classifier/base.py:58-61`). The rule classifier's confidence is matched patterns divided by all patterns, so most single-keyword misroutes show as `ambiguous`.
- `.gitignore` covers results files under `runs/` only, not those written beside a `--log` path elsewhere.

**Open questions (not verified)**

- The Codex and Gemini install commands were checked against their loader source only. Neither CLI is installed here.

## 5. Post-Remediation Health

| Check | Baseline | Final |
|---|---|---|
| pytest | 85 passed, 1 skipped | 107 passed, 0 failed, 0 skipped (`setuptools` installed; with it the baseline is 86 passed) |
| ruff (same folder and settings) | 14 | 14 |
| `claude plugin validate .` | passed, 6 warnings | passed, no warnings |
