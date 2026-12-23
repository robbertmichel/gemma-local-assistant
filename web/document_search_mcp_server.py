"""Read-only MCP search over Gemma Files with source locations."""

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from typing import Annotated

from web.document_search import refresh_index, search_documents as search_index


mcp = FastMCP("Gemma Documents")


@mcp.tool()
def index_status() -> dict:
    """Refresh changed files and report how many local files and passages are searchable."""
    return refresh_index()


@mcp.tool()
def search_documents(query: Annotated[str, Field(description="Topic to find in Gemma Files", strict=True, min_length=1, max_length=2000)],
                     limit: Annotated[int, Field(description="Maximum number of passages to return", strict=True, ge=1, le=10)] = 6) -> dict:
    """Find relevant passages in Gemma Files. Results include exact filenames and PDF page or line references."""
    return {"query": query, "results": search_index(query, limit)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
