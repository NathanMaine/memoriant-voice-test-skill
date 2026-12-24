"""An expected label the rule classifier has no keywords for must not fail silently."""

import json

import pytest
from click.testing import CliRunner

from src.cli.main import cli


def _run(tmp_path, label, *extra):
    test_set = tmp_path / "set.yaml"
    test_set.write_text(
        f"test_set_id: t\nexpected_label: {label}\nutterances:\n"
        "  - {id: u1, text: what is my balance}\n"
    )
    log = tmp_path / "log.jsonl"
    result = CliRunner().invoke(
        cli, ["run", "--test-set", str(test_set), "--log", str(log), *extra]
    )
    entry = json.loads(log.read_text().splitlines()[-1])
    return result, entry


def test_unknown_label_warns_and_marks_the_evidence(tmp_path):
    result, entry = _run(tmp_path, "book_flight", "--note", "nightly")
    assert result.exit_code == 0, result.output
    assert "no keywords for label 'book_flight'" in result.output
    assert "nightly" in entry["note"]
    assert "no keywords for label" in entry["note"]


@pytest.mark.parametrize("label", ["balance_inquiry", "Balance_Inquiry"])
def test_known_label_does_not_warn(tmp_path, label):
    result, entry = _run(tmp_path, label)
    assert "no keywords" not in result.output
    assert "no keywords" not in entry["note"]
