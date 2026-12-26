"""Start a disposable live backend for verification, with a fresh database."""
import contextlib
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import httpx

ROOT=Path(__file__).resolve().parents[1]
@contextlib.contextmanager
def live_server(use_llm=False,mcp_override=None):
    # Windows may briefly retain a handle to the subprocess log after the process exits.
    # Best-effort deletion of disposable test artifacts must not mask the test outcome.
    with tempfile.TemporaryDirectory(prefix="twiggy-test-",ignore_cleanup_errors=True) as folder:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        url=f"http://127.0.0.1:{port}"
        env={**os.environ,"DATABASE_URL":os.getenv("TEST_DATABASE_URL",""),"SQLITE_PATH":folder+"/test.db",
            "PORT":str(port),"MCP_INTERNAL_URL":mcp_override or url+"/mcp","PUBLIC_BASE_URL":url,"ORDER_STAGE_SECONDS":"30"}
        if not use_llm:
            env.update(LLM_API_KEY="",LLM_MODEL="")
        with open(folder+"/server.log","w+") as log:
            proc=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--port",str(port)],
                                  cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
            try:
                with httpx.Client(trust_env=False) as h:
                    for _ in range(100):
                        try:
                            if h.get(url+"/api/health",timeout=1).status_code==200:break
                        except httpx.HTTPError:pass
                        if proc.poll() is not None:raise RuntimeError("Backend exited")
                        time.sleep(.15)
                    else:raise RuntimeError("Backend did not start")
                yield url
            except BaseException:
                log.seek(0)
                print(log.read()[-12000:],file=sys.stderr)
                raise
            finally:
                proc.terminate()
                try:proc.wait(timeout=8)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
