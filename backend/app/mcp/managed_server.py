"""An MCP server that AgentFlow builds from its own built in tools.

AgentFlow starts this file as a separate process:
    python -m app.mcp.managed_server <config.json>
The config file holds the server name, the port and the list of tools.
Each built in tool keeps its name, description and typed inputs, so any
MCP client (another app, another agent framework) can use AgentFlow's tools.
"""

import json
import sys

from mcp.server.mcpserver import MCPServer

from app.tools.builtin import BUILTIN_TOOLS


def build_server(config: dict) -> MCPServer:
    server = MCPServer(config["name"])
    for tool_name in config["tools"]:
        builtin = BUILTIN_TOOLS[tool_name]
        server.tool(name=builtin.name, description=builtin.description)(builtin.function)
    return server


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as handle:
        config = json.load(handle)
    server = build_server(config)
    server.run(transport="streamable-http", host="127.0.0.1", port=int(config["port"]))


if __name__ == "__main__":
    main()
