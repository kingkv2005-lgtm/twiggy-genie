"""Run Claude's independent QA suite against a disposable backend."""
import os
import subprocess
import sys
from pathlib import Path
from server import live_server
ROOT=Path(__file__).resolve().parents[1]
if __name__=="__main__":
    # Test expiry without waiting for the normal five-minute production TTL.
    os.environ["CONFIRMATION_TTL_SECONDS"]="3"
    with live_server() as url:
        env={**os.environ,"TWIGGY_BASE_URL":url,"TWIGGY_MCP_URL":url+"/mcp",
             "TWIGGY_CONTRACT":"contract.json","TWIGGY_FIXTURES":"fixtures.json"}
        result=subprocess.run([sys.executable,"-m","pytest","-v","-rs","tests","selftests"],cwd=ROOT/"qa",env=env)
    sys.exit(result.returncode)
