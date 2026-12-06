"""MCP server: network (get_outages). Same pattern as insights.py.

Run:  python -m mcp_servers.network
Agents reach it through agents/toolbox.py (langchain-mcp-adapters, stdio); USE_MCP=false skips it.
"""
from mcp.server.fastmcp import FastMCP

from agents import tools

mcp = FastMCP("network", log_level="WARNING")
mcp.tool()(tools.get_outages)

if __name__ == "__main__":
    mcp.run()
