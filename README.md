<p align="center">
  <img src="https://img.shields.io/badge/claude--code-plugin-8A2BE2" alt="Claude Code Plugin" />
  <img src="https://img.shields.io/badge/skills-4-blue" alt="4 Skills" />
  <img src="https://img.shields.io/badge/agents-2-green" alt="2 Agents" />
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License" />
</p>

# Memoriant Voice Test Skill

A plugin and a small command-line tool for testing how well a voice intent classifier holds up when people speak imperfectly. Write a test set of utterances for one intent, add noise and disfluency, classify every variant, and keep the evidence.

A successful run gives you a pass / fail / ambiguous result for every utterance, one line in an append-only evidence log, and a per-utterance results file that keeps each variant's tags for scoring. It works on text transcripts; it does not process audio.

![Walkthrough: plugin check, clean run, noise injection, noisy run, warnings, evidence and score](docs/demo/gifs/01-hero-walkthrough.gif)

*Recorded from real runs on synthetic data. The two skill steps replay saved output from headless runs and are labeled on screen. [Full-resolution video](docs/demo/videos/01-walkthrough.mp4).*

**No servers. No Docker.**

<!-- current-status:start -->
## Current status

Last update applied: 2026-12-30.

**Changed in this update**

- The run skill now accepts the bundled test sets and uses the same pass/fail rule as the CLI.
- Added [ROADMAP.md](ROADMAP.md): current limits, the plan and open decisions.

**Checked**

- On macOS: 110 tests pass.
- One live run of the skill matched the CLI on all 75 utterances.

**Not checked**

- Codex CLI, Gemini CLI, the two agents and Windows.
<!-- current-status:end -->

## Recent Changes

| Change | What you see now |
|--------|------------------|
| Skills carry frontmatter | Codex CLI and Gemini CLI need it to load a skill. Checked against their loader source; neither CLI was run. |
| Skills and CLI agree | The run skill accepts the bundled test sets and follows the CLI's pass/fail rule. The rule classifier knows five labels; other labels get a warning. |
| Tagged results are saved | Each run writes `results-<timestamp>.json`, so scoring can compare clean and noisy variants. |
| No silent 0% from the CLI's LLM option | It warns that it makes no API call yet, and marks the evidence entry. |
| `python -m src.cli.main` works | The commands in `src/README.md` used to exit without doing anything. |
| Install and security docs corrected | Removed a Codex flag that current Codex rejects; `SECURITY.md` now describes the Python code in `src/`. |

![Warnings for an unknown label and for the LLM scaffold](docs/demo/gifs/03-guardrails.gif)

Details and open items: [AUDIT_AND_PLAN.md](AUDIT_AND_PLAN.md).

## Install

### Claude Code (primary)
```bash
/plugin marketplace add NathanMaine/memoriant-marketplace
/plugin install memoriant-voice-test-skill@memoriant-marketplace
```

### OpenAI Codex CLI
```bash
git clone https://github.com/NathanMaine/memoriant-voice-test-skill.git ~/.codex/skills/voice-test
```

### Gemini CLI
```bash
gemini extensions install https://github.com/NathanMaine/memoriant-voice-test-skill.git --consent
```

## How It Works

There are two ways to run a test set. The **skills** are instructions your coding assistant follows. The **`voice-lab` CLI** in `src/` is ordinary Python. The skills do not call the CLI. They accept the same test set field names, apply the same rule-based pass/fail rule and share the `runs/` folder.

### System architecture

```mermaid
flowchart LR
    TS["Test set<br/>YAML or JSON"]

    subgraph SKILLS["Plugin skills, run by your assistant"]
        INJ["inject-noise"]
        RUN["run-voice-tests"]
        SCORE["score-robustness"]
        REVIEW["review-evidence"]
    end

    subgraph CLI["voice-lab CLI in src/"]
        LOAD["Loader and validation"]
        CLASSIFY["Runner and classifier"]
        REPORT["Reporter"]
        LOG["Evidence logger"]
    end

    subgraph FILES["runs/ folder"]
        JSONL[("evidence.log.jsonl")]
        RES[("results-*.json")]
    end

    TS --> INJ
    INJ -->|"augmented test set"| TS
    TS --> RUN
    TS --> LOAD --> CLASSIFY --> REPORT --> LOG
    RUN --> JSONL
    RUN --> RES
    LOG --> JSONL
    LOG --> RES
    JSONL --> SCORE
    RES --> SCORE
    JSONL --> REVIEW
```

The CLI and the skills currently write slightly different field names in the log (`passes` / `fails` against `pass` / `fail`). This is an open item.

### One `voice-lab run`, start to finish

```mermaid
sequenceDiagram
    actor U as You
    participant C as CLI
    participant L as Loader
    participant K as Classifier
    participant F as runs folder

    U->>C: voice-lab run --test-set file
    C->>L: load and validate
    alt invalid test set
        L-->>C: LoaderError
        C-->>U: message, exit code 1
    else valid
        L-->>C: test set
        opt unknown label, or LLM scaffold
            C-->>U: warning on stderr
        end
        loop each utterance
            C->>K: predict(text, labels)
            K-->>C: label and confidence
            Note over C,K: a classifier exception counts as ambiguous, with no retry
        end
        C-->>U: report as text or JSON
        C->>F: append one log line
        C->>F: write results file
        opt results file cannot be written
            C-->>U: warning, run still succeeds
        end
    end
```

### How the CLI decides each outcome

```mermaid
stateDiagram-v2
    [*] --> Predicted
    Predicted --> Pass: label matches expected
    Predicted --> NoMatch: label differs
    NoMatch --> Ambiguous: label is "ambiguous"
    NoMatch --> Ambiguous: confidence below 0.5
    NoMatch --> Fail: otherwise
    Pass --> [*]
    Ambiguous --> [*]
    Fail --> [*]
```

The bundled rule classifier knows five labels: `balance_inquiry`, `transfer_funds`, `support_request`, `cancel_service` and `greeting`. Its confidence is the share of a label's keyword patterns that matched, so a wrong guess from a single keyword usually shows as `ambiguous` rather than `fail`.

## Walkthrough

All data below is synthetic.

| | |
|---|---|
| **1. Check the plugin.** Four skills and two agents load. | **2. Run a clean set.** Four utterances in, four passes out, one log entry. |
| ![Step 1 - plugin validation and inventory](docs/demo/screenshots/01-overview.png) | ![Step 2 - clean baseline run](docs/demo/screenshots/02-clean-run.png) |
| **3. Inject noise.** The skill turns 4 utterances into 28 tagged variants. The source file is not changed. | **4. Run the variants.** 27 pass; the clipped phrase "money in checking" is ambiguous. |
| ![Step 3 - recorded inject-noise output](docs/demo/screenshots/03-inject-noise.png) | ![Step 4 - noisy run report](docs/demo/screenshots/04-noisy-run.png) |
| **5. Read the warnings.** A 0% that means nothing is flagged on screen and in the log. | **6. Keep the evidence.** One log line per run, plus per-utterance results with tags. |
| ![Step 5 - warnings](docs/demo/screenshots/05-guardrails.png) | ![Step 6 - evidence log, tagged result and tests](docs/demo/screenshots/06-evidence.png) |

**7. Score it.** `score-robustness` reads the log and results files.

![Step 7 - recorded score-robustness report](docs/demo/screenshots/07-score.png)

Read that 90/100 with care. It is one recorded run on 28 utterances with one noise level. With a single run per test set, run consistency (weight 0.10) could not be measured and was left out, so 90 was the highest score possible. The skill does not define how to handle a missing component, so another run may score it differently.

![Noise injection followed by the noisy run](docs/demo/gifs/02-noise-to-failures.gif)

## Skills

| Skill | Command | What It Does |
|-------|---------|-------------|
| **Run Voice Tests** | `/run-voice-tests` | Execute YAML/JSON test sets, produce pass/fail/ambiguous report + JSONL evidence |
| **Inject Noise** | `/inject-noise` | Generate noisy utterance variants: background noise, disfluency, phrasing, speed |
| **Score Robustness** | `/score-robustness` | Weighted robustness score (0-100, grade A-F) across noise type dimensions |
| **Review Evidence** | `/review-evidence` | Browse, filter, export, and maintain the JSONL evidence log |

## Agents

| Agent | Best Model | Specialty |
|-------|-----------|-----------|
| **Voice Test Runner** | Sonnet 4.6 | Test execution, classification, evidence logging |
| **Robustness Analyst** | Opus 4.6 + extended thinking | Score computation, failure pattern analysis, recommendations |

## Quick Start

```bash
# Run a clean test set
/run-voice-tests

# Generate noisy variants to expand coverage
/inject-noise

# Run the augmented test set
/run-voice-tests

# Score robustness across noise types
/score-robustness

# Review historical test results
/review-evidence
```

## Test Set Format

```yaml
id: balance_inquiry_v1
description: "Balance inquiry intent tests"
expected_intent: balance_inquiry
utterances:
  - text: "What's my account balance?"
    tags: [clean]
  - text: "um what is my like balance or whatever"
    tags: [disfluent]
  - text: "check balance"
    tags: [short]
```

The skills and CLI also accept `test_set_id`, `expected_label` and an `id` on every utterance. Examples are in [src/fixtures/](src/fixtures/).

## Robustness Score

An illustration of the report format, not a recorded run:

```
ROBUSTNESS SCORE: 76/100  Grade: C

Component Scores:
  Clean baseline:       88% → 88 pts (×0.20 = 17.6)
  Noise resilience:     71% → 71 pts (×0.30 = 21.3)
  Disfluency resilience: 68% → 68 pts (×0.25 = 17.0)
  Confidence handling:  80% → 80 pts (×0.15 = 12.0)
  Run consistency:      ±4% → 85 pts (×0.10 =  8.5)
```

## Noise Injection Types

| Type | Effect |
|------|--------|
| Background noise | Word drops and substitution artifacts |
| Disfluency | Filler words, repetition, false starts |
| Phrasing mutation | Shortening, lengthening, indirect phrasing |
| Speed/accent tags | Metadata tags for evaluation context |

## Use Cases

- Pre-deployment NLU testing for voice assistants
- Tracking robustness improvements across model versions
- Identifying which noise types break your classifier
- Generating evidence for voice system quality reviews
- Building regression test suites for voice NLU systems

## Using the CLI

The source from [NathanMaine/voice-robustness-testing-agent](https://github.com/NathanMaine/voice-robustness-testing-agent) is bundled in `src/`, with fixes made here.

```bash
# Requires Python 3.10+
cd src
pip install -e ".[dev]"
```

```bash
# Run a test set from a YAML/JSON file
voice-lab run --test-set fixtures/balance_inquiry.yaml

# Show help
voice-lab --help
```

Evidence is appended to `runs/evidence.log.jsonl` (JSONL, one entry per run). Each run also saves its per-utterance results, with tags, to `results-<timestamp>.json` in the same folder. These files contain utterance text; `.gitignore` excludes the results files under `runs/`.

The LLM classifier (`--classifier llm`) is a scaffold: it reads `LLM_API_KEY` but makes no API call yet, so every utterance is reported as `ambiguous`. Implement the call in `src/src/classifier/llm_adapter.py` and set `implemented = True` there before relying on it. A working version exists in the source repository and has not been brought over yet; see [ROADMAP.md](ROADMAP.md).

### Tests

```bash
# from src/
python -m pytest
```

## Run the Demo Yourself

This records everything in [docs/demo/](docs/demo/) again from a temporary copy of the repository. It needs `ffmpeg` on your `PATH`; the plugin scene is included when the `claude` CLI is installed.

```bash
# from the repository root
pip install click pyyaml pytest setuptools playwright pillow
python -m playwright install chromium
python scripts/demo/run_demo_capture.py
```

The two skill steps replay [saved output](scripts/demo/recorded/). Add `--record` to make it again with two headless `claude -p` runs, which use your Claude plan.

## Source Repository

Built from [NathanMaine/voice-robustness-testing-agent](https://github.com/NathanMaine/voice-robustness-testing-agent). Security notes are in [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE) for details.
