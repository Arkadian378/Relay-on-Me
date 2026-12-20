"""Persistent local simulators, one MuJoCo model and graphics context per process."""
import multiprocessing as mp
from traceback import format_exc

from .environments import build
from .multiagent import MultiAgentEnv
from .peer import ROLES


def _worker(pipe, spec, mode):
    try:
        with MultiAgentEnv(build(spec), mode) as env:
            pipe.send((True, None))
            while True:
                command, payload = pipe.recv()
                if command == "close":
                    break
                if command == "reset":
                    result = env.reset(seed=payload)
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
    def __init__(self, specs, mode="state"):
        if not specs or mode not in ("state", "vision"):
            raise ValueError("Expected at least one map and state or vision mode")
        ctx = mp.get_context("spawn")
        self.workers = []
        self.current = {}
        self.states = {}
        try:
            for spec in specs:
                parent, child = ctx.Pipe()
                process = ctx.Process(target=_worker, args=(child, spec, mode), daemon=True)
                process.start()
                child.close()
                self.workers.append((parent, process))
            for pipe, _ in self.workers:
                self._receive(pipe)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _receive(pipe):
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
                result, self.states[i] = self._receive(self.workers[i][0])
                if command == "step" and (result[2] or result[3]):
                    self.current.pop(i)
                else:
                    self.current[i] = result[0]
                results[i] = result
            return results
        except BaseException:
            self.close()
            raise

    def reset(self, seeds=None):
        """Map slot index to seed. Omit seeds to reset every slot to its map default."""
        if seeds is None:
            seeds = dict.fromkeys(range(len(self.workers)))
        return self._batch("reset", seeds)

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
