"""Persistent local simulators, one MuJoCo model and graphics context per process."""
import multiprocessing as mp
from contextlib import ExitStack
from multiprocessing.connection import wait
import sys
from traceback import format_exc

from .environments import build
from .multiagent import MultiAgentEnv
from .peer import ROLES


def _worker(pipe, spec, mode, state_version, ablation):
    try:
        with ExitStack() as stack:
            options = dict(state_version=state_version,ablation=ablation)
            env = stack.enter_context(MultiAgentEnv(build(spec), mode, **options))
            pipe.send((True, None))
            while True:
                command, payload = pipe.recv()
                if command == "close":
                    break
                if command == "reset":
                    seed, replacement = payload
                    if replacement is not None and replacement != spec:
                        stack.close()
                        spec = replacement
                        env = stack.enter_context(MultiAgentEnv(build(spec), mode, **options))
                    result = env.reset(seed=seed)
                elif command == "step":
                    result = env.step(payload)
                else:
                    raise ValueError("Unknown worker command")
                if not env.active:
                    result[-1].update(events=env.events, distance_m=env.distance)
                pipe.send((True, (result, env.state())))
    except (EOFError, BrokenPipeError):
        pass
    except Exception:
        pipe.send((False, format_exc()))
    finally:
        pipe.close()


class ParallelEnv:
    """Run independent layouts in lockstep. Reset finished slots explicitly."""
    def __init__(self, specs, mode="state", *, state_version=1, ablation=None):
        if not specs or mode not in ("state", "vision"):
            raise ValueError("Expected at least one map and state or vision mode")
        if getattr(sys.modules["__main__"], "__file__", None) == "<stdin>":
            raise RuntimeError("Run multiprocessing from a saved script or python -m")
        ctx = mp.get_context("spawn")
        self.workers = []
        self.current = {}
        self.states = {}
        try:
            for spec in specs:
                parent, child = ctx.Pipe()
                process = ctx.Process(target=_worker, args=(child, spec, mode, state_version, ablation), daemon=True)
                process.start()
                child.close()
                self.workers.append((parent, process))
            for worker in self.workers:
                self._receive(worker)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _receive(worker):
        pipe, process = worker
        if pipe not in wait([pipe, process.sentinel], timeout=120):
            raise RuntimeError(f"Worker {process.pid} exited or timed out")
        ok, value = pipe.recv()
        if not ok:
            raise RuntimeError(value)
        return value

    def _batch(self, command, payloads):
        if not self.workers:
            raise RuntimeError("Pool is closed")
        if not payloads or not set(payloads) <= set(range(len(self.workers))):
            raise ValueError("Invalid worker selection")
        results = {}
        try:
            for i, payload in payloads.items():
                self.workers[i][0].send((command, payload))
            for i in payloads:
                result, self.states[i] = self._receive(self.workers[i])
                if command == "step" and (result[2] or result[3]):
                    self.current.pop(i)
                else:
                    self.current[i] = result[0]
                results[i] = result
            return results
        except BaseException:
            self.close()
            raise

    def reset(self, seeds=None, *, specs=None):
        """Reset selected slots, optionally loading a new map in the existing worker."""
        if seeds is None:
            seeds = dict.fromkeys(range(len(self.workers)))
        specs = {} if specs is None else specs
        if not set(specs) <= set(seeds):
            raise ValueError("Only reset slots can change maps")
        return self._batch("reset", {i: (seed, specs.get(i)) for i, seed in seeds.items()})

    def step(self, actions):
        """Map slot to joint action. Validate the entire batch before moving any rover."""
        for i, pair in actions.items():
            if i not in self.current:
                raise RuntimeError("Reset this slot before stepping")
            if set(pair) != set(ROLES):
                raise ValueError("Expected actions for both rovers")
            for role in ROLES:
                self.current[i][role].decode(pair[role])
        return self._batch("step", actions)

    def close(self):
        for pipe, _ in self.workers:
            try:
                pipe.send(("close", None))
            except OSError:
                pass
            pipe.close()
        for _, process in self.workers:
            process.join(timeout=5)
            if process.is_alive():
                process.terminate()
                process.join()
            process.close()
        self.workers.clear()
        self.current.clear()
        self.states.clear()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
