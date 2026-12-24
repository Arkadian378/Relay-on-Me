"""Verify the CUDA runtime, policy parity and disposable updates in local MuJoCo."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import platform

import torch

from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.learning.networks import MAPPO
from .check_networks import check


def cuda_info():
    if not torch.cuda.is_available():
        raise RuntimeError(f"No CUDA device visible to PyTorch {torch.__version__}. "
                           "Check the interpreter, GPU driver and PyTorch wheel.")
    gpu = torch.cuda.get_device_properties(0)
    return dict(python=platform.python_version(),torch=str(torch.__version__),
                cuda=torch.version.cuda,cudnn=torch.backends.cudnn.version(),
                gpu=gpu.name,capability=[gpu.major,gpu.minor],memory_mib=gpu.total_memory//2**20)


@torch.no_grad()
def parity(mode, version, seed):
    """Check both actors and the critic on the same initial conditions with identical weights."""
    torch.manual_seed(seed)
    cpu = MAPPO(mode,state_version=version).eval()
    gpu = deepcopy(cpu).to("cuda").eval()
    layout = generate("warehouse",7,version=2,shape="u")
    with MultiAgentEnv(layout,mode,state_version=version) as env:
        obs,_ = env.reset(seed=seed)
        state = torch.as_tensor(env.state()).unsqueeze(0)
        errors = {}

        def compare(name, expected, actual):
            actual = actual.cpu()
            torch.testing.assert_close(actual,expected,rtol=1e-4,atol=1e-5)
            errors[name] = (actual-expected).abs().max().item()

        for role,view in obs.items():
            a,b = cpu.actors[role],gpu.actors[role]
            compare(role,a(*a.inputs([view])).probs,b(*b.inputs([view])).probs)
        compare("critic",cpu(state),gpu(state.cuda()))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--steps",type=int,default=32)
    args = parser.parse_args()
    torch.set_num_threads(1)
    report = dict(runtime=cuda_info(),checks=[])
    for mode,version in (("state",3),("vision",1),("vision",3)):
        errors = parity(mode,version,7)
        update = check(mode,"cuda",args.steps,state_version=version)
        report["checks"].append(dict(max_abs_error=errors,**update))
    result = json.dumps(report,indent=2,allow_nan=False)
    print(result)
    if args.output:
        args.output.parent.mkdir(exist_ok=True,parents=True)
        with args.output.open("x",encoding="utf-8") as file:
            print(result,file=file)


if __name__ == "__main__":
    main()
