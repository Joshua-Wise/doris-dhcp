"""Entry point for the frozen (PyInstaller) Doris agent.

Differences from run.py:
- The event loop policy is pinned to Proactor: the DHCP service drives
  PowerShell via asyncio.create_subprocess_exec, which raises
  NotImplementedError on a Selector loop.
- uvicorn.run receives the app object rather than the "agent.main:app"
  import string, so PyInstaller's static analysis follows the imports.
"""

import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import uvicorn

from agent.config import settings
from agent.main import app

if __name__ == "__main__":
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        loop="asyncio",
        log_level="info",
    )
