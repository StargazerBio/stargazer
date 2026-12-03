"""
### Notebook-to-dashboard SDK issue reporting.

Preparation is local and records the MCP server's environment, which can
be different from the notebook kernel. Submission authenticates using the
notebook project's existing Union API key; the dashboard holds the GitHub
App credential and fixes the destination repository.

spec: [docs/architecture/mcp-server.md](../architecture/mcp-server.md)
"""

import asyncio
import os
import platform
from importlib.metadata import PackageNotFoundError, version
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import aiohttp
from flyte.remote._client.auth._auth_utils import decode_api_key
from flyte.remote._client.auth._authenticators.client_credentials import (
    ClientCredentialsAuthenticator,
)
from flyte.remote._client.auth._client_config import RemoteClientConfigStore
from flyte.remote._client.auth._session import normalize_rpc_endpoint
from mcp.server.mcpserver.exceptions import ToolError


def _public_text(title: str, body: str) -> tuple[str, str]:
    """Redact known environment credentials, and bound the public payload."""
    for name, value in os.environ.items():
        if (
            value
            and len(value) >= 8
            and any(
                part in name.upper()
                for part in ("TOKEN", "SECRET", "PASSWORD", "API_KEY")
            )
        ):
            title = title.replace(value, "[REDACTED]")
            body = body.replace(value, "[REDACTED]")
    if not title.strip() or len(title) > 256:
        raise ToolError("Supply an issue title of 1 to 256 characters.")
    if not body.strip() or len(body) > 50000:
        raise ToolError("Supply an issue body of 1 to 50000 characters.")
    return title, body


def prepare(title: str, body: str) -> dict:
    """Build a local draft from public text and clearly labeled runtime versions."""
    title, body = _public_text(title, body)
    lines = ["", "## MCP server environment", f"- Python: {platform.python_version()}"]
    for package in ("stargazer-bio", "marimo", "flyte"):
        try:
            installed = version(package)
        except PackageNotFoundError:
            installed = "unavailable"
        lines.append(f"- {package}: {installed}")
    image = os.environ.get("STARGAZER_POD_IMAGE")
    if image:
        lines.append(f"- Notebook runtime image: {image}")
    elif image := os.environ.get("STARGAZER_NOTEBOOK_IMAGE"):
        lines.append(f"- Notebook base image: {image}")
    lines.append(
        "\nThese versions describe the MCP server, not necessarily the notebook kernel."
    )
    title, body = _public_text(title, body + "\n" + "\n".join(lines))
    return {"report_id": str(uuid4()), "title": title, "body": body, "submitted": False}


async def _dashboard_headers() -> dict[str, str]:
    """Exchange the pod's existing project key for a signed Union access token."""
    key = os.environ.get("_UNION_EAGER_API_KEY")
    if not key:
        raise ToolError(
            "Issue submission needs the hosted notebook's project credential."
        )
    try:
        endpoint, client_id, secret, _ = decode_api_key(key)
        endpoint = normalize_rpc_endpoint(endpoint)
        auth = ClientCredentialsAuthenticator(
            client_id=client_id,
            client_credentials_secret=secret,
            endpoint=endpoint,
            cfg_store=RemoteClientConfigStore(endpoint),
        )
        async with asyncio.timeout(30):
            await auth.refresh_credentials()
            headers = await auth.get_auth_headers()
    except Exception:
        raise ToolError(
            "Could not authenticate to the dashboard with the notebook's project credential."
        ) from None
    if headers is None or not headers.headers:
        raise ToolError("The notebook's project credential produced no access token.")
    # Auth discovery can name flyte-authorization for control-plane RPCs,
    # but Union’s app gateway accepts the same token as Authorization.
    return {"Authorization": next(iter(headers.headers.values()))}


async def submit(report_id: str, title: str, body: str) -> dict:
    """Send reviewed public text once; preserve the report ID on an uncertain outcome."""
    dashboard = os.environ.get("STARGAZER_ADMIN_URL", "").rstrip("/")
    url = urlsplit(dashboard)
    if (
        url.scheme != "https"
        or not url.netloc
        or url.username
        or url.password
        or url.query
        or url.fragment
    ):
        raise ToolError("Issue submission needs a hosted dashboard HTTPS URL.")
    try:
        report_id = str(UUID(report_id))
    except ValueError:
        raise ToolError("Use the report_id returned by prepare_issue_report.") from None
    title, body = _public_text(title, body)
    headers = await _dashboard_headers()
    try:
        async with (
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as client,
            client.post(
                dashboard + "/issues",
                json={"report_id": report_id, "title": title, "body": body},
                headers=headers,
                allow_redirects=False,
            ) as response,
        ):
            if response.status not in (200, 201):
                try:
                    data = await response.json()
                except ValueError, aiohttp.ContentTypeError:
                    data = {}
                if not isinstance(data, dict):
                    data = {}
                detail = (
                    data.get("detail")
                    or data.get("error")
                    or "The dashboard refused the report."
                )
                raise ToolError(
                    f"{detail} (HTTP {response.status}; report ID {report_id})"
                )
            result = await response.json()
    except TimeoutError, aiohttp.ClientError:
        raise ToolError(
            f"The dashboard's response was lost. Keep report ID {report_id}; retry only with this same ID and text."
        ) from None
    if (
        not isinstance(result, dict)
        or result.get("report_id") != report_id
        or not result.get("url", "").startswith(
            "https://github.com/StargazerBio/stargazer/issues/"
        )
    ):
        raise ToolError(
            f"Unexpected reporting response; keep report ID {report_id} and check existing issues."
        )
    return result
