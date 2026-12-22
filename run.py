import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uvicorn
from agent.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "agent.main:app",
        host=settings.host,
        port=settings.port,
        log_level="info",
    )
