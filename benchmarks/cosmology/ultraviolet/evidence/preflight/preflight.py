from pathlib import Path
import tempfile,json,sys,os
from compile_linux import remote,build

os.environ.update(CARGO_PROFILE_DEV_DEBUG="0",CARGO_PROFILE_TEST_DEBUG="0")
with tempfile.TemporaryDirectory(dir="/tmp",prefix="openmhd-") as tmp:
    remote.SOURCE = Path(tmp)/"source"
    remote.RUNTIME = Path(tmp)/"runtime"
    build(sys.argv[1])
