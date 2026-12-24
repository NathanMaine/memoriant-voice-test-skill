"""Checks that what the plugin and docs promise actually works (offline)."""

import importlib
import json
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from src.cli.main import cli
from src.runner.loader import LoaderError, load_test_set

SRC = Path(__file__).resolve().parents[1]
ROOT = SRC.parent


def test_plugin_agents_field_is_omitted_or_lists_files():
    manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
    agents = manifest.get("agents", [])
    paths = [agents] if isinstance(agents, str) else agents
    assert all(p.endswith(".md") and (ROOT / p).is_file() for p in paths)


@pytest.mark.skipif(shutil.which("claude") is None, reason="claude CLI not installed")
def test_claude_plugin_validate_passes():
    proc = subprocess.run(
        ["claude", "plugin", "validate", str(ROOT)],
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_build_backend_is_importable():
    pytest.importorskip("setuptools")
    text = (SRC / "pyproject.toml").read_text()
    backend = re.search(r'^build-backend\s*=\s*"([^"]+)"', text, re.MULTILINE).group(1)
    module, _, attr = backend.partition(":")
    obj = importlib.import_module(module)
    if attr:
        obj = getattr(obj, attr)
    assert callable(obj.build_wheel)


@pytest.mark.parametrize("doc", ["README.md", "skills/run-voice-tests/SKILL.md"])
def test_documented_test_set_example_loads(doc, tmp_path):
    text = (ROOT / doc).read_text()
    blocks = [b for b in re.findall(r"```yaml\n(.*?)```", text, re.DOTALL) if "utterances:" in b]
    path = tmp_path / "example.yaml"
    path.write_text(blocks[0])
    ts = load_test_set(path)
    assert ts.test_set_id == "balance_inquiry_v1"
    assert ts.expected_label == "balance_inquiry"
    assert len({u.id for u in ts.utterances}) == len(ts.utterances) > 0
    assert ts.utterances[0].metadata["tags"] == ["clean"]


def test_documented_json_example_loads(tmp_path):
    text = (ROOT / "skills/run-voice-tests/SKILL.md").read_text()
    path = tmp_path / "example.json"
    path.write_text(re.search(r"```json\n(.*?)```", text, re.DOTALL).group(1))
    assert load_test_set(path).test_set_id == "support_request_v1"


def test_native_format_still_requires_utterance_id(tmp_path):
    path = tmp_path / "noid.yaml"
    path.write_text("test_set_id: x\nexpected_label: y\nutterances:\n  - text: hi\n")
    with pytest.raises(LoaderError, match="missing 'id' or 'text'"):
        load_test_set(path)


def _readme_commands():
    text = (ROOT / "README.md").read_text()
    return [
        shlex.split(line, comments=True)[1:]
        for block in re.findall(r"```bash\n(.*?)```", text, re.DOTALL)
        for line in block.splitlines()
        if line.startswith("voice-lab ")
    ]


def test_readme_cli_commands_run(tmp_path, monkeypatch):
    shutil.copytree(SRC / "fixtures", tmp_path / "fixtures")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    commands = _readme_commands()
    assert commands
    for args in commands:
        result = CliRunner().invoke(cli, args)
        assert result.exit_code == 0, f"voice-lab {' '.join(args)}: {result.output}"


def test_readme_names_the_env_var_the_code_reads():
    readme = (ROOT / "README.md").read_text()
    exported = re.findall(r"^export (\w*API_KEY)=", readme, re.MULTILINE)
    code = (SRC / "src" / "classifier" / "llm_adapter.py").read_text()
    for name in exported:
        assert f'"{name}"' in code, f"README exports {name}, which the code never reads"


@pytest.mark.parametrize("component", ["Noise resilience", "Disfluency resilience"])
def test_resilience_does_not_reward_worse_noisy_results(component):
    text = (ROOT / "skills/score-robustness/SKILL.md").read_text()
    expr = re.search(rf"- {component}\s+× [\d.]+ \(([^)]+)\)", text).group(1)

    def score(noisy):
        values = {"clean_pass_rate": 0.9, "noise_pass_rate": noisy, "disfluent_pass_rate": noisy}
        return min(eval(expr, {"__builtins__": {}}, values), 1.0)

    assert score(0.45) < score(0.9)


@pytest.mark.parametrize("doc", ["README.md", "skills/score-robustness/SKILL.md"])
def test_example_score_equals_sum_of_its_components(doc):
    text = (ROOT / doc).read_text()
    headline = int(re.search(r"ROBUSTNESS SCORE: (\d+)/100", text).group(1))
    parts = [float(p) for p in re.findall(r"\(×0\.\d+ =\s*([\d.]+)\)", text)]
    assert len(parts) == 5
    assert headline == round(sum(parts))
