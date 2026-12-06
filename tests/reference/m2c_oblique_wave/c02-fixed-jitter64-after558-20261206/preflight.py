"""Replay both original captured checkpoints before scheduling their successors."""
import subprocess
import sys
from pathlib import Path

from advance_slurm_residual_segment import prepare, read, require, write
from slurm_residual_segments import file_pin
from submit_slurm_residual_array import rebound

here=Path.cwd()
template,base=map(Path,sys.argv[1:3])
digest=sys.argv[3]
require(file_pin(template/"inputs.sha256")["sha256"]==digest
        and (template/"submission/job-id.txt").read_text().strip()=="558","same released active template")
subprocess.run(["sha256sum","--quiet","--strict","-c","inputs.sha256"],cwd=template,check=True)
original=read(template/"submission/intent.json")["argv"]
labelled=("c02-jitter64-standing-checkpoint-589-job412","c02-jitter64-travelling-checkpoint-583-job365")
records={}
for task,name in enumerate(labelled):
    before=base/name
    case=template/"cases"/str(task)
    original_request=read(case/"segment.json")
    registered=read(case/"expected.json")["parent_native"]
    stage=here/f"preflight-{task}"
    result=prepare(template,before,stage,task,registered)
    require(result["finished"] is False and original_request==read(stage/"cases"/str(task)/"segment.json")
            and result["checkpoint"]==original_request["previous"]
            and result["preflight"]["executed_native"] is False,
            "same real archived checkpoint and original segment request")
    subprocess.run(["sha256sum","--quiet","--strict","-c","inputs.sha256"],cwd=stage,check=True)
    bound=rebound(original,stage,"unused-preflight-name",task)
    require(f"--array={task}" in bound and "--array=0-1" not in bound and bound.count("--hold")==1
            and "--mem=32G" in bound and "--cpus-per-task=8" in bound
            and "--time=12:00:00" in bound and bound[-2:]==[str(stage/"replay.sbatch"),str(stage)],
            "selected task and unchanged resource flags, without duplicating hold")
    records[str(task)]={k:result[k] for k in ("parent","checkpoint","time","inputs","seconds_per_step")}
    records[str(task)]["native_executed"]=result["preflight"]["executed_native"]
for action,expected in ((lambda:prepare(template,base/labelled[0],here/"bad-receipt",0,
                                       {"sha256":"0"*64,"bytes":0}),"authenticated parent receipt"),
                        (lambda:rebound(original,here/"preflight-0","unused",2),
                         "the selected task must belong to the registered array")):
    try:
        action()
    except ValueError as exc:
        require(str(exc)==expected,"the distinct negative exercise")
    else:
        raise ValueError("the bad parent or task was accepted")
require(not (here/"bad-receipt").exists(),"reject bad parent before creating a new stage")
write(here/"preflight.json",dict(cases=records,bad_receipt_rejected=True,wrong_task_rejected=True,
       source=file_pin(here/"controller.sha256"),template=file_pin(template/"inputs.sha256"),
       live_native_started=False))
print((here/"preflight.json").read_text(),end="")
