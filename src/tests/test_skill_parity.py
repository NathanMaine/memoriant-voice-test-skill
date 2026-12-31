"""The run-voice-tests skill must agree with the CLI (audit findings F17 and F18)."""

import re

import yaml

from src.classifier.rule_based import DEFAULT_KEYWORD_MAP
from tests.test_audit_fixes import ROOT

RUN_SKILL = (ROOT / "skills/run-voice-tests/SKILL.md").read_text(encoding="utf-8")


def test_skill_keyword_map_matches_the_cli():
    block = re.search(r"```yaml\n# keyword-map\n(.*?)```", RUN_SKILL, re.DOTALL)
    assert block, "the run skill has no keyword map"
    assert yaml.safe_load(block.group(1)) == DEFAULT_KEYWORD_MAP


def test_skill_accepts_the_field_names_of_the_bundled_fixtures():
    for path in (ROOT / "src/fixtures").iterdir():
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name in set(data) - {"description", "utterances"}:
            assert f"`{name}`" in RUN_SKILL, f"{path.name}: {name}"


def test_runner_agent_has_no_rule_of_its_own():
    agent = (ROOT / "agents/voice-test-runner-agent.md").read_text(encoding="utf-8")
    assert "skills/run-voice-tests/SKILL.md" in agent
    assert not re.search(r"HIGH|MEDIUM|LOW", agent)
