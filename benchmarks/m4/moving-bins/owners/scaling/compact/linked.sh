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
sha256sum --strict --quiet -c compare.sha256
(cd ../motionrows-edd5d603e2
grep -qx 'COMPLETE 5139' build-5139.log
echo '9a7a5e3b9c0611e1cf8965044624b1f19bc6de6d49f41f0c3c472264c60e47e1  driver
c560e61a66c2336f808ae6c8ca615f99f45edd16990ff5698d8933b20542747b  checks.sha256'|sha256sum --strict --quiet -c -
sha256sum --strict --quiet -c binary.sha256 checks.sha256 inputs.sha256)
d="linked-$SLURM_JOB_ID"
mkdir "$d"
for version in prior trial;do
    mkdir "$d/$version"
    binary=./driver
    if test "$version" = prior; then binary=../motionrows-edd5d603e2/driver;fi
    srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1 \
        --nodes=1 -n 4 --ntasks-per-node=4 --cpus-per-task=2 \
        --output="$d/$version/rank-%t.txt" --error="$d/$version/rank-%t.log" \
        python3.12 -B affinity.py "$binary" 2 --peers --sync-rows --compact-lloyd \
        --owner-proofs --local-lloyd --local-sweeps --incident-supports --owner-columns \
        --owner-lloyd --split-mean --split-gas --owner-rollback \
        irregular mixed new end "$d/$version/checkpoint" assembly
done
python3.12 -B linked_comparison.py "$d"
sha256sum "$d/record.json"
echo "COMPLETE $SLURM_JOB_ID"
