"""Run synthetic regression tests in a fresh source-only directory, without data."""
from pathlib import Path
import os
import shutil
import sys
import tempfile

def main():
    repo=Path(__file__).resolve().parents[1]
    # Exclude all datasets/results, git history, credentials and environments.
    with tempfile.TemporaryDirectory(prefix="nifty-source-tests-") as temp:
        root=Path(temp)
        for name in ("src","scripts","tests"):
            src=repo/name
            for f in src.rglob("*.py"):
                target=root/name/f.relative_to(src)
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(f,target)
        # Optional existing local pricing oracle: import only the dependency folder.
        oracle=repo/".phase1_deps"/"QuantLib"
        if oracle.is_dir():
            sys.path.insert(0,str(oracle.parent))
        protected=tuple(str(repo/p).lower() for p in ("data","outputs","phase0_samples",".git"))
        def guard(event,args):
            if event in ("subprocess.Popen","os.system","os.startfile"):
                raise OSError("Offline synthetic suite: child processes disabled")
            if event.startswith("socket.") and event!="socket.gethostname":
                raise RuntimeError("Offline synthetic suite: external communication/processes disabled")
            if event=="open" and args and isinstance(args[0],(str,bytes,os.PathLike)):
                path=os.path.abspath(os.fsdecode(args[0])).lower()
                if any(path==p or path.startswith(p+os.sep) for p in protected):
                    raise RuntimeError("Offline synthetic suite: private repo data inaccessible")
        # Audit before pytest and numeric dependencies; no plugin autoload.
        os.chdir(root)
        os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"]="1"
        os.environ["OPENBLAS_NUM_THREADS"]="1"
        os.environ["OMP_NUM_THREADS"]="1"
        sys.path.insert(0,str(root/"src"))
        sys.path.insert(0,str(root/"scripts"))
        sys.addaudithook(guard)
        import pytest
        try:
            return pytest.main(["-q","-rs",str(root/"tests"),"-p","no:cacheprovider"])
        finally:
            os.chdir(repo)
if __name__=="__main__":
    raise SystemExit(main())
