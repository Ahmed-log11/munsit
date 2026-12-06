"""MCP server: customers (find_affected_customers, notify_customers). Same pattern as insights.py.

Run:  python -m mcp_servers.customers
Agents reach it through agents/toolbox.py (langchain-mcp-adapters, stdio); USE_MCP=false skips it.
"""
from mcp.server.fastmcp import FastMCP

from agents import tools

mcp = FastMCP("customers", log_level="WARNING")
mcp.tool()(tools.find_affected_customers)
mcp.tool()(tools.notify_customers)

if __name__ == "__main__":
    mcp.run()
