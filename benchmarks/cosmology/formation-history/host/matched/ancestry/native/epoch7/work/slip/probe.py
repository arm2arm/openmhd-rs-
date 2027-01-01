"""Instrument a temporary source tree. No change to the work posted by the solver."""
from hashlib import sha256

SOURCE = "5f3448e2698abdb3f56a1893588983a961200fba"
GAS = "4fa1f9ab1fe44f57cbfb34907d442d9901db6356ce54e4866d69779845d318fe"
FLOW = "3d166f70e74e3e87837913ada8f99cde318fcd2a32d171f67f066ac3135eb57a"


def instrument(root):
    folder = root/"crates/galaxy-sim/src"
    path = folder/"cosmic.rs"
    if (sha256(path.read_bytes()).hexdigest() != FLOW or
            sha256((folder/"gas.rs").read_bytes()).hexdigest() != GAS):
        raise ValueError("unexpected gas or gravity source")
    marker = "    fn flow(&mut self, whole: f64, strength: f64)"
    prefix, flow = path.read_text().split(marker)
    start = "            let lags = match self.gas.transport"
    end = "            let own = self.gas.own();"
    if flow.count(start) != 1 or flow.count(end) != 1:
        raise ValueError("unexpected flow")
    flow = flow.replace(start, """            assert!(self.sources.is_none() && self.divided.is_none());
            let mut probe = self.gas.clone();
""" + start)
    flow = flow.replace(end, end + """
            let other = probe.step_with_transport_work(&prepared, ds)?;
            assert_eq!(self.gas.cells, probe.cells);
            assert_eq!(self.gas.sites, probe.sites);
            assert_eq!(lags.len(), other.lags.len());
            assert_eq!(own, 0..lags.len());
            let mut sums = [0.0; 6];
            for i in own.clone() {
                let old = strength * dot(lags[i], self.pull[i]);
                let new = strength * dot(other.lags[i], self.pull[i]);
                let change = new - old;
                let values = [old, new, change, old.abs(), new.abs(), change.abs()];
                for (sum, value) in sums.iter_mut().zip(values) {
                    *sum += value;
                }
            }
            println!("PROBE {} {ds} {strength} {sums:?}", own.len());""")
    path.write_text(prefix + marker + flow)
    return dict(flow=FLOW, gas=GAS, instrumented=sha256(path.read_bytes()).hexdigest())
