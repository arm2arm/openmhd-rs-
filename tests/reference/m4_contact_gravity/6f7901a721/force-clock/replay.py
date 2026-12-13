"""Recompute the twelve comparisons and the reference with NumPy."""
import gzip
import json
import math
from pathlib import Path
import tempfile
from review import review


def equal(left,right):
    if isinstance(left,dict):
        assert left.keys()==right.keys()
        for key in left:
            equal(left[key],right[key])
    elif isinstance(left,list):
        assert len(left)==len(right)
        for a,b in zip(left,right):
            equal(a,b)
    elif isinstance(left,float):
        assert math.isclose(left,right,rel_tol=1.e-10,abs_tol=1.e-10), (left,right)
    else:
        assert left==right, (left,right)


root=Path(__file__).parent
traces=json.loads(gzip.decompress((root/'traces.json.gz').read_bytes()))
values=json.loads((root/'measurements.json').read_text())
assert len(values)==13 and traces.keys()==values.keys()
with tempfile.TemporaryDirectory() as work:
    for name in sorted(traces):
        assert Path(name).name==name
        path=Path(work)/name
        path.write_text(traces[name])
        current=review(path)
        equal(values[name],current)
        print(name, 'checked', current['drift'][1])
