"""
Servidor MCP de SD Pay — HACKATON.
Automatiza los flujos manuales de la app: subir la foto de una boleta, dividirla, crear cobros y ver quién pagó.
Todo cobro queda "por confirmar" en la app: el asistente nunca mueve plata.

Correr (stdio):  python mcp_sdpay_HACKATON.py
Config de cliente MCP (Claude Desktop):
  {"command": "<ruta>/.venv/bin/python", "args": ["<ruta>/mcp_sdpay_HACKATON.py"],
   "env": {"SDPAY_API_URL": "https://<dominio-sdpay>/api/v1", "SDPAY_API_KEY": "sdp_..."}}
La llave se crea en SD Pay → Perfil → Conectar asistente.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp.server.mcpserver import MCPServer  # noqa: E402

from app.services.agent.sdpay_HACKATON import FUNCIONES  # noqa: E402

mcp = MCPServer("sdpay", instructions=(
    "Opera la cuenta SD Pay del usuario: escanear boletas (foto), dividir la cuenta entre personas, preparar cobros "
    "y revisar quién pagó. Los cobros quedan por confirmar: entrega siempre url_en_app para que la persona los apruebe. "
    "Antes de dividir, muestra los ítems y confirma con la persona quién consumió qué."))
for f in FUNCIONES:
    mcp.tool()(f)

if __name__ == "__main__":
    mcp.run()
