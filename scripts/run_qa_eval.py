"""Independent evaluation (with safe refusals treated as correct for infeasible examples)."""
import os
import subprocess
import sys
from pathlib import Path
from server import live_server
ROOT=Path(__file__).resolve().parents[1]
if __name__=="__main__":
    with live_server(use_llm="--llm" in sys.argv) as url:
        env={**os.environ,"TWIGGY_BASE_URL":url,"TWIGGY_CONTRACT":"contract.json","EVAL_DEFAULT_BUDGET":"500"}
        output=ROOT/"reports"/("qa-evaluation-llm.json" if "--llm" in sys.argv else "qa-evaluation-local.json")
        code=subprocess.run([sys.executable,"eval/run_eval.py","--out",str(output)],cwd=ROOT/"qa",env=env).returncode
    sys.exit(code)
