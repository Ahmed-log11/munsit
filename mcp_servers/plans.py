"""MCP server: plans (get_plan_catalog, cost_of_option). Same pattern as insights.py.

Run:  python -m mcp_servers.plans
Agents reach it through agents/toolbox.py (langchain-mcp-adapters, stdio); USE_MCP=false skips it.
"""
from mcp.server.fastmcp import FastMCP

from agents import tools

mcp = FastMCP("plans", log_level="WARNING")
mcp.tool()(tools.get_plan_catalog)
mcp.tool()(tools.cost_of_option)

if __name__ == "__main__":
    mcp.run()
