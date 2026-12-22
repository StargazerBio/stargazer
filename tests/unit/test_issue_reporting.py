"""Notebook MCP reports are drafts until explicitly submitted."""

from types import SimpleNamespace

import aiohttp
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from stargazer import issue_reporting, server

ISSUES = "https://github.com/StargazerBio/stargazer/issues"


@pytest.fixture
def dashboard(monkeypatch):
    """A hosted notebook's dashboard: records each POST and answers as told."""

    fake = SimpleNamespace(
        status=201,
        body={"url": f"{ISSUES}/321", "number": 321},
        error=None,
        posts=[],
    )

    class Response:
        status = property(lambda self: fake.status)

        async def __aenter__(self):
            if fake.error:
                raise fake.error
            return self

        async def __aexit__(self, *exc):
            return False

        async def json(self):
            return fake.body

    class Session:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        def post(self, url, **kwargs):
            fake.posts.append((url, kwargs))
            return Response()

    async def headers():
        return {"Authorization": "Bearer project-jwt"}

    monkeypatch.setenv("STARGAZER_ADMIN_URL", "https://dashboard.example/")
    monkeypatch.setattr(issue_reporting, "_dashboard_headers", headers)
    monkeypatch.setattr(issue_reporting.aiohttp, "ClientSession", Session)
    return fake


def test_prepare_issue_is_local_and_labels_server_versions(monkeypatch):
    monkeypatch.delenv("STARGAZER_ADMIN_URL", raising=False)
    draft = server.prepare_issue_report(
        title="SDK fails on submission", body="Expected a run; received ValueError."
    )
    assert draft["title"] == "SDK fails on submission"
    assert set(draft) == {"title", "body", "submitted"}
    assert "Expected a run; received ValueError." in draft["body"]
    assert "MCP server environment" in draft["body"]
    assert "stargazer-bio" in draft["body"]
    assert draft["submitted"] is False


@pytest.mark.parametrize("url", [None, "http://dashboard.example"])
async def test_submit_refuses_without_hosted_dashboard(monkeypatch, url):
    monkeypatch.delenv("STARGAZER_ADMIN_URL", raising=False)
    if url:
        monkeypatch.setenv("STARGAZER_ADMIN_URL", url)
    with pytest.raises(ToolError, match="hosted dashboard"):
        await server.submit_issue_report(title="SDK fails", body="Repro")


async def test_submit_posts_redacted_text_and_returns_the_issue(dashboard, monkeypatch):
    monkeypatch.setenv("EXAMPLE_API_KEY", "private-value-for-test")
    result = await server.submit_issue_report(
        title="SDK fails", body="Repro with private-value-for-test"
    )
    assert result == {"url": f"{ISSUES}/321", "number": 321}
    assert dashboard.posts == [
        (
            "https://dashboard.example/issues",
            {
                "json": {"title": "SDK fails", "body": "Repro with [REDACTED]"},
                "headers": {"Authorization": "Bearer project-jwt"},
                "allow_redirects": False,
            },
        )
    ]


async def test_submit_passes_on_the_dashboard_refusal(dashboard):
    dashboard.status = 503
    dashboard.body = {"error": "Issue reporting is not configured."}
    with pytest.raises(ToolError) as refusal:
        await server.submit_issue_report(title="SDK fails", body="Repro")
    assert str(refusal.value) == "Issue reporting is not configured. (HTTP 503)"


async def test_submit_error_without_a_reason_says_to_check_issues(dashboard):
    dashboard.status = 504
    dashboard.body = ["gateway timeout"]
    with pytest.raises(ToolError) as failure:
        await server.submit_issue_report(title="SDK fails", body="Repro")
    assert "HTTP 504" in str(failure.value)
    assert ISSUES in str(failure.value)


@pytest.mark.parametrize("error", [TimeoutError(), aiohttp.ClientConnectionError()])
async def test_lost_response_says_the_report_may_have_been_filed(dashboard, error):
    dashboard.error = error
    with pytest.raises(ToolError) as failure:
        await server.submit_issue_report(title="SDK fails", body="Repro")
    assert "may have been filed" in str(failure.value)
    assert ISSUES in str(failure.value)
    assert len(dashboard.posts) == 1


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


async def test_project_token_uses_the_app_gateway_authorization_header(monkeypatch):
    import base64

    class Authenticator:
        """The control plane advertises a different header than the app gateway."""

        def __init__(self, **kwargs):
            pass

        async def refresh_credentials(self):
            pass

        async def get_auth_headers(self):
            return SimpleNamespace(
                headers={"flyte-authorization": "Bearer project-jwt"}
            )

    monkeypatch.setenv(
        "_UNION_EAGER_API_KEY", base64.b64encode(b"host:client:secret:org").decode()
    )
    monkeypatch.setattr(
        issue_reporting, "ClientCredentialsAuthenticator", Authenticator
    )
    assert await issue_reporting._dashboard_headers() == {
        "Authorization": "Bearer project-jwt"
    }
