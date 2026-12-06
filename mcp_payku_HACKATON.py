"""
Servidor MCP con las mismas tools Payku que usa el agente — HACKATON.
Cualquier cliente MCP (Claude Desktop, otro agente) puede hablar con la cuenta Payku.

Correr (stdio):  python mcp_payku_HACKATON.py
Config de cliente MCP:
  {"command": "<ruta>/.venv/Scripts/python.exe", "args": ["<ruta>/mcp_payku_HACKATON.py"]}
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # para que importe `app` aunque el cliente lo lance desde otra carpeta

from mcp.server.mcpserver import MCPServer  # noqa: E402

from app.services.agent.payku_HACKATON import FUNCIONES  # noqa: E402

mcp = MCPServer("payku", instructions="Consulta la cuenta Payku (sandbox): ventas, wallet, payouts, liquidaciones y links de cobro.")
for f in FUNCIONES:
    mcp.tool()(f)

if __name__ == "__main__":
    mcp.run()
