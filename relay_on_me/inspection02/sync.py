"""Create or download Inspection 02 in Cyberwave without starting cloud physics."""
import argparse
import logging
from io import BytesIO

import mujoco as mj
import numpy as np
from cyberwave.rest.models.environment_procedural_primitive_bulk_create_schema import (
    EnvironmentProceduralPrimitiveBulkCreateSchema as Batch,
)

from relay_on_me.diagnostics.playground import ASSET, START_Y, playground_client, prepare
from relay_on_me.local_motion import load_scene
from relay_on_me.inspection02.warehouse import ARCHIVE, SCENE, boxes, objects


def verify_export(data):
    """Validate all boxes and both initial positions before replacing the local ZIP."""
    model, prefixes = load_scene(BytesIO(data))
    state = mj.MjData(model)
    mj.mj_forward(model, state)
    for role, y in START_Y.items():
        xyz = state.body(prefixes[role] + "base_footprint").xpos
        if not np.allclose(xyz, [0, y, 0.05], atol=1e-5):
            raise SystemExit(f"Unexpected spawn for {role}: {xyz}")
    indices = set(np.flatnonzero(model.geom_type == mj.mjtGeom.mjGEOM_BOX))
    for name, pos, size, _ in boxes():
        matches = [i for i in indices if np.allclose(state.geom_xpos[i], pos)
                   and np.allclose(2*model.geom_size[i], size)
                   and np.allclose(state.geom_xmat[i], np.eye(3).ravel())]
        # Cyberwave exports separate visual and collision boxes per primitive.
        if len(matches) != 2 or {int(model.geom_group[i]) for i in matches} != {2, 3}:
            raise SystemExit(f"Unexpected geometry for {name} in the Cyberwave export.")
        indices.difference_update(matches)


def sync(build):
    specs = list(objects())
    if build and ARCHIVE.exists():
        raise SystemExit("Local Inspection 02 export exists. Check the scene and use --export.")
    cw = playground_client()
    try:
        workspace, = cw.workspaces.list()
        beast = cw.assets.get_by_registry_id(ASSET)
        pair = prepare(cw, workspace, beast, build, SCENE)
        env = pair["Scout"].environment_uuid
        scene = cw.environments.get(env)
        if scene.name != SCENE or scene.has_running_simulation:
            raise SystemExit("Unexpected scene or active simulation.")
        if build:
            if (scene.settings or {}).get("procedural_primitives"):
                raise SystemExit("Scene already contains geometry. Use --export.")
            result = cw.api.src_app_api_environments_create_environment_procedural_primitives_bulk(
                env, Batch(procedural_primitives=specs))
            print("Created", len(result.procedural_primitives), "fixed primitives", flush=True)
        data = cw.environments.export_mujoco_scene(env)
    finally:
        cw.disconnect()
    verify_export(data)
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    temp = ARCHIVE.with_suffix(".zip.tmp")
    temp.write_bytes(data)
    temp.replace(ARCHIVE)
    print(f"Verified both spawns and {len(specs)} boxes in {ARCHIVE.name} ({len(data)} bytes)")


if __name__ == "__main__":
    logging.disable(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build", action="store_true", help="Create the layout once and export it")
    mode.add_argument("--export", action="store_true", help="Download and check the existing scene")
    try:
        sync(parser.parse_args().build)
    except Exception as exc:
        print(type(exc).__name__, getattr(exc, "status", None))
        raise SystemExit(1) from None
