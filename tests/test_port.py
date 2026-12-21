"""HTTP port precedence: MCP_PORT (fleet-wide), then PORT, then 11010."""

from grandorgue_mcp.server import resolve_port


def test_default():
    assert resolve_port({}) == 11010


def test_port():
    assert resolve_port({"PORT": "12000"}) == 12000


def test_mcp_port_wins():
    assert resolve_port({"MCP_PORT": "39812", "PORT": "12000"}) == 39812
