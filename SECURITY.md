# Security Policy

## What This Plugin Does

The repository has two parts:

- **The plugin:** markdown instruction files (`skills/*/SKILL.md` and `agents/*.md`) and JSON manifests. Voice test execution, noise injection and robustness scoring through the skills are performed by your coding assistant using its standard tools.
- **A bundled Python CLI:** the `voice-lab` package in `src/`, with its tests. It runs only if you install or invoke it yourself. It depends on `click` and `pyyaml`, reads the test set you point it at with `yaml.safe_load` or `json`, and makes no network calls.

## Data Handling

Voice utterance data you give the skills is processed by your AI coding assistant. If it uses a cloud model, that text is sent to the model provider, whichever classifier you choose. The `voice-lab` CLI processes data on your machine only.

- Test set files (YAML/JSON) are read from your local workspace
- Evidence logs are written locally to `runs/evidence.log.jsonl`
- Per-utterance results, including utterance text, are written beside the log as `results-<timestamp>.json`
- Robustness reports are written to your local `runs/` directory
- No test data or evidence is transmitted to external servers by this plugin

## LLM Classifier Mode

If you choose the `llm` classifier in the `run-voice-tests` skill, your coding assistant classifies each utterance with its own model. The CLI option `voice-lab run --classifier llm` is a scaffold that sends nothing.

## File Safety

The skills write to the `runs/` and `fixtures/` subdirectories of your current workspace. The CLI writes to `runs/` under the folder you run it from, or beside the path you pass to `--log`.

## Reporting a Vulnerability

If you discover a security issue, please report it privately through this repository's Security tab ("Report a vulnerability"). If that option is not there, open an issue asking for a private contact, with no details in it (do not open a public issue).

We will respond within 48 hours and provide a fix timeline.

## Auditing This Plugin

This repository is small enough to audit:
1. All files are text, with no compiled binaries
2. Review any SKILL.md or agent file to see exactly what instructions are given to the AI
3. Review the Python code in `src/src/` before installing the CLI
4. `.claude-plugin/plugin.json` points to `skills/`; agents are discovered from `agents/`
