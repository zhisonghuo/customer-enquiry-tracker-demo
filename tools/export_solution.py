"""Export the solution from the Dev environment into solution/, without private values.

  python tools/export_solution.py

The files are those of the exported package, so zipping the content of solution/ gives a package that can be imported.
The daily check then runs in UTC; change its time zone after the import.
"""
from __future__ import annotations

import base64
import io
import shutil
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import push_check  # noqa: E402
from tools.dataverse import SOLUTION, Dataverse  # noqa: E402

TARGET = ROOT / "solution"


def clean(name: str, content: bytes, settings: dict[str, str]) -> bytes:
    return content.replace(settings["TIME_ZONE"].encode(), b"UTC") if name.startswith("Workflows/") else content


def export(dv: Dataverse, seconds: int = 900) -> bytes:
    job = dv.call("POST", "ExportSolutionAsync", {"SolutionName": SOLUTION, "Managed": False})
    end = time.time() + seconds
    while (state := dv.call("GET", f"asyncoperations({job['AsyncOperationId']})?$select=statecode,statuscode,message"))["statecode"] != 3:
        if time.time() > end:
            raise TimeoutError("the export did not finish in time")
        time.sleep(5)
    if state["statuscode"] != 30:
        raise RuntimeError(f"the export failed: {state['message']}")
    return base64.b64decode(dv.call("POST", "DownloadSolutionExportData", {"ExportJobId": job["ExportJobId"]})["ExportSolutionFile"])


def main() -> int:
    dv = Dataverse()
    package = zipfile.ZipFile(io.BytesIO(export(dv)))
    if TARGET.exists():
        shutil.rmtree(TARGET)
    for name in package.namelist():
        path = TARGET / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(clean(name, package.read(name), dv.settings))
    print(f"{len(package.namelist())} files written")
    return push_check.main(["--path", str(TARGET)])


if __name__ == "__main__":
    raise SystemExit(main())
