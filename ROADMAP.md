# Roadmap and project status

Last updated: 2026-12-30. Work is paused here.

**Goal:** a working platform for voice and NLU robustness testing, where results do not depend on how a coding assistant reads instructions.

## Where it stands

Checked:

- 110 tests pass on macOS.
- `claude plugin validate .` passes.
- The plugin installs from the marketplace over HTTPS, with 4 skills and 2 agents.
- `inject-noise`, `score-robustness` and the pruning step of `review-evidence` were run live on 2026-12-28.
- `run-voice-tests` was run live on 5 test sets (75 utterances) without running any code. All 75 matched the CLI on prediction, confidence, outcome and tags. This was one run.

Not checked:

- Codex CLI and Gemini CLI.
- The two agents.
- Windows.
- CSV export in `review-evidence`.
- The confidence bands added to `score-robustness`.

## The main limitation

The skills are instructions that an assistant follows. The assistant classifies, decides pass or fail and computes the score itself, so one matching run does not guarantee the next one, especially on large test sets.

## Options

| Option | How it works | Trade-off |
|---|---|---|
| **A. Skills run the CLI** (recommended) | Each skill runs a `voice-lab` command and reports its output | Needs Python; the user may be asked to approve the command |
| B. MCP server | The same code is exposed as tools | Cleaner calls; one more thing to install and maintain |
| C. Check the assistant's work | A script verifies each run | Smallest change; errors are caught, not prevented |
| D. Hosted service with a dashboard | Web app with stored runs and team access | Much more work; drops "no servers" |

## Plan for option A

Not started.

1. **Bring over the LLM classifier.** [voice-robustness-testing-agent](https://github.com/NathanMaine/voice-robustness-testing-agent) has a working one for OpenAI-compatible servers (Ollama by default), added 2026-12-27. The copy in `src/` here is still a placeholder. See "Two copies of the code" below.
2. **Add commands.** The CLI only has `run`. Add `inject-noise`, `score` and `review`, and have the skills call them.
3. **Make noise repeatable.** Generate it by rule with a fixed seed. Save assistant-written paraphrases, review them once and reuse them unchanged.
4. **Define scoring.** Exact formulas for every component, including missing data. One evidence log format.
5. **Simplify setup.** One command that installs the Python dependencies.
6. **Add a gate.** `voice-lab run --fail-under 80`, so a build can fail without any assistant.
7. **Test the user's own system.** Add adapters for a web endpoint or a local command. Save each response. For models, report how often repeated calls disagree.

Done when: the same test set and the same classifier responses always give the same report and score, and every number a skill reports comes from a file the CLI wrote.

Noise is currently imitated by editing text. Audio and speech recognition are not covered, and are out of scope unless decided otherwise.

## Two copies of the code

`src/` here and `voice-robustness-testing-agent` have diverged. The rule classifier is identical.

| Only in voice-robustness-testing-agent | Only in `src/` here |
|---|---|
| Working LLM classifier | Utterance tags in reports |
| Run stops when the model server is unavailable | Per-run `results-<timestamp>.json` |
| Requires `click>=8.2` | Skill test set field names |
| | Warnings for an unknown label |
| | Skill and CLI parity tests |

When merging, remove the "makes no API call yet" warning in `src/src/cli/main.py`, and update the LLM text in `README.md` and `SECURITY.md`. Then decide on one home for the code, so this does not happen again.

## Open decisions

1. **What should the platform test:** a web endpoint, an LLM, another NLU product or real audio? This decides the order of the plan.
2. **Scoring formulas** for low-confidence handling, run consistency and missing components.
3. **Log field names:** the CLI writes `passes` / `fails`; the skills expect `pass` / `fail` / `classifier` / `pass_rate`.
4. **Low-confidence wrong answers** count as `ambiguous`, not `fail`. Confirm this is intended.

Smaller deferred items are listed as B2, B5 and F12-F15 in [AUDIT_AND_PLAN.md](AUDIT_AND_PLAN.md).

## Known install problem

Claude Code may fetch the plugin over SSH. Without GitHub SSH set up, the install fails with `Host key verification failed`. Either set up SSH for GitHub, or tell git to use HTTPS:

```bash
git config --global url."https://github.com/".insteadOf git@github.com:
```

This applies to all your GitHub SSH addresses, including pushes.
