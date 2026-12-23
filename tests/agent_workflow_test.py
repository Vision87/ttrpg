from pathlib import Path


ROOT = Path(__file__).parents[1]
COORDINATOR = (ROOT / ".github/agents/multi-agent-review.agent.md").read_text()
REVIEW_PROMPT = (ROOT / ".github/prompts/opsx-review.prompt.md").read_text()


def test_coordinator_defines_bounded_packet_and_review_ledger() -> None:
    for field in (
        "**Change**",
        "**Scope**",
        "**Allowed files**",
        "**Evidence**",
        "**Owner**",
        "**Status**",
        "**Disposition**",
        "**Verification**",
    ):
        assert field in COORDINATOR


def test_reviewers_are_read_only_and_roles_are_scope_selected() -> None:
    assert "Review agents are read-only." in COORDINATOR
    assert "Correctness and regression" in REVIEW_PROMPT
    assert "Architecture and scope" in REVIEW_PROMPT
    assert "Contract and tests" in REVIEW_PROMPT
    assert "Security" in REVIEW_PROMPT
    assert "when the change touches trust boundaries" in REVIEW_PROMPT


def test_all_findings_require_disposition_and_clean_convergence() -> None:
    assert "Do not mark the task complete" in COORDINATOR
    assert "full applicable pass has no open findings" in COORDINATOR
    assert "openspec validate" in COORDINATOR
    assert "never declare success" in COORDINATOR
    assert "The coordinator records disposition" in REVIEW_PROMPT
