---
name: run-voice-tests
description: "Run a YAML or JSON voice NLU test set against a rule-based or LLM classifier, report pass, fail and ambiguous results, and append to the evidence log. Use when asked to run voice robustness tests or evaluate a voice test set."
---

# run-voice-tests

Execute a voice NLU test set against a classifier and produce a robustness report with aggregate pass/fail/ambiguous statistics.

## Trigger

User says something like:
- `/run-voice-tests`
- "run voice robustness tests"
- "test my voice NLU system"
- "evaluate this voice test set"

## What This Skill Does

Loads a YAML or JSON voice test set, runs each utterance through a classifier (rule-based or LLM), determines pass/fail/ambiguous outcomes, and produces a structured report. Evidence is logged to a JSONL file for tracking over time.

## Step-by-Step Instructions

### Step 1: Locate the Test Set

Ask the user for a test set file path. Accept:
- YAML files (`.yaml` / `.yml`)
- JSON files (`.json`)

If not provided, look for `fixtures/` directory in the workspace and list available test sets.

### Step 2: Validate Test Set Format

YAML format:
```yaml
id: balance_inquiry_v1
description: "Balance inquiry intent tests"
expected_intent: balance_inquiry
utterances:
  - text: "What's my account balance?"
    tags: [clean]
  - text: "check balance"
    tags: [short]
  - text: "um what is my like balance or whatever"
    tags: [disfluent]
```

JSON format:
```json
{
  "id": "support_request_v1",
  "expected_intent": "support_request",
  "utterances": [
    {"text": "I need help", "tags": ["short"]},
    {"text": "please help me with my account", "tags": ["clean"]}
  ]
}
```

Either set of field names is valid, the same as for the `voice-lab` CLI:

| Meaning | Name used above | Also accepted |
|---------|-----------------|---------------|
| Test set ID | `id` | `test_set_id` |
| Expected label | `expected_intent` | `expected_label` |

Utterance tags come from `tags` or `metadata.tags`. An utterance may carry an `id`; if it has none, number them `u1`, `u2`, ... in order.

Required fields: a test set ID, an expected label and a non-empty `utterances` list (each with `text`).
If validation fails, report which fields are missing and stop.

### Step 3: Select Classifier

Ask the user: "Which classifier backend? Options: `rule` (keyword-matching, default) or `llm` (requires LLM access)."

Default to `rule`.

**Rule-based classifier:**

This is the same rule the `voice-lab` CLI uses, so both give the same results. Apply the patterns literally: do not add synonyms, build your own keyword list or judge the intent yourself. Each pattern is a regular expression, searched case-insensitively anywhere in the utterance.

```yaml
# keyword-map
balance_inquiry:
  - '\bbalance\b'
  - '\bhow much\b'
  - '\baccount\b.*\b(left|have|money)\b'
  - '\bmoney\b.*\bhave\b'
transfer_funds:
  - '\btransfer\b'
  - '\bsend\b.*\bmoney\b'
  - '\bmove\b.*\bfunds\b'
support_request:
  - '\bhelp\b'
  - '\bsupport\b'
  - '\bproblem\b'
  - '\bissue\b'
  - '\bspeak\b.*\bagent\b'
cancel_service:
  - '\bcancel\b'
  - '\bterminate\b'
  - '\bend\b.*\b(service|subscription|plan)\b'
greeting:
  - '\bhello\b'
  - '\bhi\b'
  - '\bhey\b'
  - '\bgood\s+(morning|afternoon|evening)\b'
```

You can apply the patterns yourself; no code is needed. A short script is fine if running one is permitted, but if it is not, do not stop or ask: apply them yourself.

For each utterance:

1. Score every label above (and the expected label) by how many of its patterns match. A pattern counts once.
2. If the highest score is 0, or two or more labels share it, the prediction is `ambiguous` with confidence 0.
3. Otherwise the prediction is the highest-scoring label. Confidence is its score divided by its number of patterns, to 3 decimals.

If the expected label is not in the map, warn `no keywords for label '<label>', so the pass rate is not meaningful`, and add that warning to the evidence note.

**LLM classifier:**
- Prompt: "Classify this utterance into one of these intents: [list intents]. Respond with the intent name and a confidence from 0 to 1. Utterance: '<text>'"
- Parse the response for the intent label and confidence

**Outcome (both classifiers), first match wins:**

1. Prediction equals the expected label (ignoring case) → `pass`, whatever the confidence
2. Prediction is `ambiguous` → `ambiguous`
3. Confidence is below 0.5 → `ambiguous`
4. Otherwise → `fail`

### Step 4: Classify Each Utterance

For each utterance in the test set:

| Field | Value |
|-------|-------|
| text | original utterance text |
| classified_intent | classifier output |
| confidence | number from 0 to 1 |
| outcome | pass / fail / ambiguous, by the rules in Step 3 |
| tags | from test set |

### Step 5: Generate Report

```
Voice Robustness Test Report
═══════════════════════════════════════════════════════
Test Set:    <id>
Description: <description>
Expected:    <expected_intent>
Classifier:  <rule|llm>
Run time:    <ISO timestamp>

Results:
  Total utterances: <N>
  Pass:             <N> (<pct>%)
  Fail:             <N> (<pct>%)
  Ambiguous:        <N> (<pct>%)
  Pass rate:        <pct>%

Failures:
  "<utterance text>" → classified as: <intent> (confidence: <number>)
  "<utterance text>" → classified as: <intent> (confidence: <number>)

Ambiguous:
  "<utterance text>" → classified as: <intent> (confidence: <number>)

Tag Breakdown:
  [clean]     <N> utterances: <pass>P / <fail>F / <ambig>A
  [short]     <N> utterances: <pass>P / <fail>F / <ambig>A
  [disfluent] <N> utterances: <pass>P / <fail>F / <ambig>A
```

### Step 6: Append Evidence Log

Append a JSONL entry to `runs/evidence.log.jsonl`:

```json
{
  "timestamp": "<ISO>",
  "test_set_id": "<id>",
  "classifier": "<rule|llm>",
  "total": N,
  "pass": N,
  "fail": N,
  "ambiguous": N,
  "pass_rate": 0.NN,
  "note": "<optional note>"
}
```

### Step 7: Save Per-Utterance Results

The evidence log holds only totals. `score-robustness` needs each utterance's tags, so also write `runs/results-<timestamp>.json` (the same timestamp as the log entry, with `:` replaced by `-`):

```json
{
  "timestamp": "<ISO>",
  "test_set_id": "<id>",
  "classifier": "<rule|llm>",
  "results": [
    {"text": "<utterance>", "tags": ["clean"], "predicted_label": "<intent>", "confidence": 0.25, "outcome": "pass"}
  ]
}
```

## Output Files

- Terminal: full test report
- `runs/evidence.log.jsonl`: appended evidence entry
- `runs/results-<timestamp>.json`: per-utterance results with tags
