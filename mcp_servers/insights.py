"""MCP server: insights (get_problem, get_evidence). Pattern for the other 3 servers:
network.py (get_outages), plans.py (get_plan_catalog, cost_of_option),
customers.py (find_affected_customers, notify_customers).

Run:  python -m mcp_servers.insights
Agents connect via langchain-mcp-adapters; USE_MCP=false makes them call agents.tools directly.
"""
from mcp.server.fastmcp import FastMCP

from agents import tools

mcp = FastMCP("insights", log_level="WARNING")
mcp.tool()(tools.get_problem)
mcp.tool()(tools.get_evidence)

if __name__ == "__main__":
    mcp.run()
