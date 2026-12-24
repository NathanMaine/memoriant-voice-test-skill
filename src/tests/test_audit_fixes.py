"""Regression tests for audit findings F7-F11 and F16 (see AUDIT_AND_PLAN.md)."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from src.classifier.llm_adapter import LLMClassifier
from src.cli.main import cli

SRC = Path(__file__).resolve().parents[1]
ROOT = SRC.parent

SKILL_FILES = sorted(ROOT.glob("skills/*/SKILL.md"))
AGENT_FILES = sorted(ROOT.glob("agents/*.md"))


def _frontmatter(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path.name} has no frontmatter"
    return yaml.safe_load(text.split("---\n", 2)[1])


# F7: Codex skips skills without a description; Gemini also requires a name.
@pytest.mark.parametrize("path", SKILL_FILES, ids=lambda p: p.parent.name)
def test_skill_has_name_and_description(path):
    meta = _frontmatter(path)
    assert meta["name"] == path.parent.name
    assert 0 < len(meta["description"]) <= 1024


@pytest.mark.parametrize("path", AGENT_FILES, ids=lambda p: p.stem)
def test_agent_has_name_and_description(path):
    meta = _frontmatter(path)
    assert meta["name"] == path.stem
    assert meta["description"]


# F8: current Codex rejects an unknown feature key.
@pytest.mark.parametrize("doc", ["README.md", "AGENTS.md"])
def test_docs_do_not_enable_a_nonexistent_codex_feature(doc):
    assert "--enable skills" not in (ROOT / doc).read_text(encoding="utf-8")


def _run(tmp_path, *extra, env=None, tags="[noise:medium]"):
    test_set = tmp_path / "set.yaml"
    test_set.write_text(
        "id: tagged\nexpected_intent: balance_inquiry\nutterances:\n"
        f"  - {{text: what is my balance, tags: {tags}}}\n"
    )
    log = tmp_path / "runs" / "evidence.log.jsonl"
    result = CliRunner().invoke(
        cli, ["run", "--test-set", str(test_set), "--log", str(log), *extra], env=env
    )
    assert result.exit_code == 0, result.output
    return result, log


# F9: score-robustness needs tagged per-utterance results.
def test_json_report_carries_tags(tmp_path):
    result, _ = _run(tmp_path, "--format", "json")
    assert json.loads(result.stdout)["results"][0]["tags"] == ["noise:medium"]


def test_single_string_tag_is_reported_as_a_list(tmp_path):
    result, _ = _run(tmp_path, "--format", "json", tags="disfluent")
    assert json.loads(result.stdout)["results"][0]["tags"] == ["disfluent"]


def test_each_run_saves_a_results_file_beside_the_log(tmp_path):
    _run(tmp_path)
    _, log = _run(tmp_path)
    files = sorted(log.parent.glob("results-*.json"))
    assert len(files) == 2
    saved = json.loads(files[-1].read_text())
    entry = json.loads(log.read_text().splitlines()[-1])
    assert saved["test_set_id"] == "tagged"
    assert saved["timestamp"] == entry["timestamp"]
    assert saved["classifier"] == "rule"
    assert saved["results"][0]["tags"] == ["noise:medium"]


def test_run_skill_results_schema_has_what_scoring_needs():
    text = (ROOT / "skills/run-voice-tests/SKILL.md").read_text(encoding="utf-8")
    assert "runs/results-<timestamp>.json" in text
    step = text.split("### Step 7")[1]
    schema = json.loads(re.search(r"```json\n(.*?)```", step, re.DOTALL).group(1))
    assert {"tags", "confidence", "outcome", "predicted_label"} <= set(schema["results"][0])


def test_pruning_the_log_also_removes_saved_utterances():
    text = (ROOT / "skills/review-evidence/SKILL.md").read_text(encoding="utf-8")
    step = text.split("### Step 6")[1].split("### Step 7")[0]
    assert "results-<timestamp>.json" in step


def test_saved_results_are_ignored_by_git():
    assert "results-*.json" in (ROOT / ".gitignore").read_text(encoding="utf-8")


def test_unwritable_results_file_does_not_fail_the_run(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise PermissionError("read-only folder")

    monkeypatch.setattr("src.cli.main.write_results", refuse)
    test_set = SRC / "fixtures" / "balance_inquiry.yaml"
    log = tmp_path / "evidence.jsonl"
    result = CliRunner().invoke(cli, ["run", "--test-set", str(test_set), "--log", str(log)])
    assert result.exit_code == 0, repr(result.exception)
    assert log.is_file()
    assert "per-utterance results were not saved" in result.output


# F10: the LLM scaffold must not report 0% as if it were a real result.
@pytest.mark.parametrize("key", ["", "demo_tok_000000"], ids=["no-key", "with-key"])
def test_llm_scaffold_warns_and_marks_the_evidence(tmp_path, key):
    result, log = _run(tmp_path, "--classifier", "llm", env={"LLM_API_KEY": key})
    assert "pass rate is not meaningful" in result.output
    entry = json.loads(log.read_text().splitlines()[-1])
    assert "makes no API call" in entry["note"]

    # The rule classifier must not pick up the same warning.
    result, log = _run(tmp_path)
    assert "not meaningful" not in result.output
    assert "API call" not in log.read_text().splitlines()[-1]


def test_llm_warning_stops_once_the_adapter_is_implemented(tmp_path, monkeypatch):
    monkeypatch.setattr(LLMClassifier, "implemented", True)
    result, log = _run(tmp_path, "--classifier", "llm", env={"LLM_API_KEY": "demo_tok_000000"})
    assert "not meaningful" not in result.output
    assert "API call" not in log.read_text()


def test_implemented_llm_adapter_without_a_key_is_still_marked(tmp_path, monkeypatch):
    monkeypatch.setattr(LLMClassifier, "implemented", True)
    result, log = _run(tmp_path, "--classifier", "llm", env={"LLM_API_KEY": ""})
    assert "pass rate is not meaningful" in result.output
    assert "LLM_API_KEY is not set" in json.loads(log.read_text().splitlines()[-1])["note"]


# F16: the commands in src/README.md use `python -m src.cli.main`.
def test_documented_module_command_runs(tmp_path):
    log = tmp_path / "evidence.jsonl"
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "src.cli.main", "run",
         "--test-set", "fixtures/balance_inquiry.yaml", "--log", str(log)],
        cwd=SRC, capture_output=True, text=True, timeout=60, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "Robustness Report" in proc.stdout
    assert log.is_file()


# F11: the security policy must describe the code that ships.
def test_security_policy_describes_the_bundled_code():
    text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "No executable code" not in text
    assert "no Python packages" not in text
    assert "`src/`" in text
    assert "processed locally by your AI coding assistant" not in text
