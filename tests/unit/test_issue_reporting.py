"""Notebook MCP reports are drafts until explicitly submitted."""

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from stargazer import server


def test_prepare_issue_is_local_and_labels_server_versions(monkeypatch):
    monkeypatch.delenv("STARGAZER_ADMIN_URL", raising=False)
    draft = server.prepare_issue_report(
        title="SDK fails on submission", body="Expected a run; received ValueError."
    )
    assert draft["title"] == "SDK fails on submission"
    assert draft["report_id"]
    assert "Expected a run; received ValueError." in draft["body"]
    assert "MCP server environment" in draft["body"]
    assert "stargazer-bio" in draft["body"]
    assert draft["submitted"] is False


async def test_submit_refuses_without_hosted_dashboard(monkeypatch):
    monkeypatch.delenv("STARGAZER_ADMIN_URL", raising=False)
    with pytest.raises(ToolError, match="hosted dashboard"):
        await server.submit_issue_report(
            report_id="44444444-4444-4444-8444-444444444444",
            title="SDK fails",
            body="Repro",
        )


def test_prepare_redacts_known_credentials_without_reading_notebook(monkeypatch):
    monkeypatch.setenv("EXAMPLE_API_KEY", "private-value-for-test")
    draft = server.prepare_issue_report(
        title="Failed with private-value-for-test",
        body="Traceback includes private-value-for-test and harmless context.",
    )
    assert draft["title"] == "Failed with [REDACTED]"
    assert "private-value-for-test" not in draft["body"]
    assert "[REDACTED] and harmless context." in draft["body"]


@pytest.mark.parametrize("title,body", [(" ", "repro"), ("Failure", " ")])
def test_prepare_refuses_blank_reports(title, body):
    with pytest.raises(ToolError, match="Supply an issue"):
        server.prepare_issue_report(title, body)
