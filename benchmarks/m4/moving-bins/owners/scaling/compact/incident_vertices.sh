#!/bin/bash
set -euo pipefail
umask 077
# A partition with shared CPUs can still have unused hardware.
# Refuse to run on a CPU currently shared with another job.
python3.12 -B - <<'SLOTS'
import os,re,subprocess
slot=os.environ['SLURM_JOB_ID']
nodes=subprocess.check_output(['scontrol','show','hostnames',os.environ['SLURM_JOB_NODELIST']],text=True).split()
def running():
    return subprocess.check_output(['squeue','-h','-r','-t','RUNNING,COMPLETING','-w',node,'-o','%i'],text=True).split()
def assigned(job):
    body=subprocess.check_output(['scontrol','show','job','-d',job],text=True)
    mask=set()
    for hosts,values in re.findall(r'Nodes=(\S+) CPU_IDs=([0-9,-]+)',body):
        if node not in subprocess.check_output(['scontrol','show','hostnames',hosts],text=True).split():continue
        for entry in values.split(','):
            p=list(map(int,entry.split('-')))
            mask.update(range(p[0],p[-1]+1))
    if not mask:raise ValueError('missing allocation')
    return mask
assert len(set(nodes))==int(os.environ["SLURM_JOB_NUM_NODES"]) in (1,2)
for node in nodes:
    mine=assigned(slot)
    if len(mine)*len(nodes)!=8 or any(assigned(job)&mine for job in running() if job!=slot):
        raise ValueError('timing slot is shared')
print('verified eight unshared CPUs')
SLOTS
here=$PWD
cd ..
source "$here/ohpc.sh"
cd "$here"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1
unset PYTHONOPTIMIZE PYTHONPATH
for file in inputs.sha256 binary.sha256 sample.sha256;do
    sha256sum --strict --quiet -c "$file"
done
sha256sum --strict --quiet -c checks.sha256
test "$(mpirun --version | head -1)" = "$(sed -n '3p' toolchain)"
nodes=$SLURM_JOB_NUM_NODES
p=$SLURM_NTASKS
workers=$SLURM_CPUS_PER_TASK
d="sample-$SLURM_JOB_ID"
mkdir "$d"
args=(./drift-sites "$2" "$workers" "$1")
srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1 \
    --nodes="$nodes" -n "$p" --ntasks-per-node="$((p/nodes))" --cpus-per-task="$workers" \
    --output="$d/rank-%t.txt" --error="$d/rank-%t.log" \
    python3.12 -B affinity.py "${args[@]}"
python3.12 -B incident_vertices.py "$d" "$1" "$2" "$p" "$workers" "$SLURM_JOB_ID" "$nodes"
sha256sum "$d/record.json"
echo "COMPLETE $SLURM_JOB_ID"
