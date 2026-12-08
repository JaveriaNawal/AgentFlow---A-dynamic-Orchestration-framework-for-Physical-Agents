"""A small MCP server for testing AgentFlow's MCP platform.

Run over stdio (AgentFlow starts it for you):
    python mcp_servers/demo_server.py
Run over Streamable HTTP on port 9001 (start it yourself first):
    python mcp_servers/demo_server.py --http 9001
    then use the url http://127.0.0.1:9001/mcp
"""

import sys

from mcp.server.mcpserver import MCPServer

mcp = MCPServer("AgentFlow Demo")

MENU = {
    "chicken karahi": {"price_pkr": 1800, "spicy": True, "serves": 2},
    "daal chawal": {"price_pkr": 450, "spicy": False, "serves": 1},
    "chicken biryani": {"price_pkr": 650, "spicy": True, "serves": 1},
    "kheer": {"price_pkr": 300, "spicy": False, "serves": 1},
}


@mcp.tool()
def add_numbers(a: float, b: float) -> float:
    """Add two numbers and return the sum."""
    return a + b


@mcp.tool()
def reverse_text(text: str) -> str:
    """Return the text written backwards."""
    return text[::-1]


@mcp.tool()
def menu_lookup(dish: str) -> dict:
    """Look up a dish on the demo restaurant menu and return its price and details."""
    item = MENU.get(dish.strip().lower())
    if item is None:
        return {"found": False, "dish": dish, "menu": sorted(MENU)}
    return {"found": True, "dish": dish, **item}


if __name__ == "__main__":
    if "--http" in sys.argv:
        port = int(sys.argv[sys.argv.index("--http") + 1])
        mcp.run(transport="streamable-http", host="127.0.0.1", port=port)
    else:
        mcp.run(transport="stdio")
