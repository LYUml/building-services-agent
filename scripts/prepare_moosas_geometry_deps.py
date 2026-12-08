"""Install the pinned pure-Python geometry wheels into a new shared BSA runtime directory."""
import hashlib
import io
import shutil
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from uuid import uuid4
from zipfile import ZipFile


ROOT=Path(__file__).resolve().parents[1]
WHEELS=(
    ("https://files.pythonhosted.org/packages/f4/31/e9b6f04288dcd3fa60cb3179260d6dad81b92aef3063d679ac7d80a827ea/rdflib-7.1.4-py3-none-any.whl",
     "72f4adb1990fa5241abd22ddaf36d7cafa5d91d9ff2ba13f3086d339b213d997"),
    ("https://files.pythonhosted.org/packages/05/e7/df2285f3d08fee213f2d041540fa4fc9ca6c2d44cf36d3a035bf2a8d2bcc/pyparsing-3.2.3-py3-none-any.whl",
     "a749938e02d6fd0b59b356ca504a24982314bb090c383e3cf201c95ef7e2bfcf"),
)


def install():
    target=ROOT/"tools/moosas-geometry-deps"
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(exist_ok=True)
    dest=target.with_name("moosas-install-"+uuid4().hex)
    dest.mkdir()
    try:
        for url,sha in WHEELS:
            with urlopen(url,timeout=60) as response:
                data=response.read()
            if hashlib.sha256(data).hexdigest()!=sha:
                raise ValueError("Wheel differs from the published release")
            with ZipFile(io.BytesIO(data)) as wheel:
                for info in wheel.infolist():
                    path=PurePosixPath(info.filename)
                    if path.is_absolute() or ".." in path.parts:
                        raise ValueError("Unexpected wheel member")
                    if info.is_dir():continue
                    output=dest.joinpath(*path.parts)
                    output.parent.mkdir(parents=True,exist_ok=True)
                    with wheel.open(info) as src,output.open("xb") as dst:
                        shutil.copyfileobj(src,dst)
        dest.rename(target)
    finally:
        if dest.is_dir() and dest.resolve().parent==target.parent.resolve():
            shutil.rmtree(dest)
    return target


if __name__=="__main__":
    print(install())
