"""Check or reposition the two Inspection 02 front cameras without starting physics."""
import argparse
from io import BytesIO
import logging
import math
import time

from relay_on_me.diagnostics.playground import ASSET, playground_client, prepare
from relay_on_me.local_motion import ROLES, load_scene
from .camera import LENS_M
from .sync import verify_export
from .warehouse import SCENE

SENSOR = "front_camera"
STOCK = (-.0583, 0., -.010)
ROTATION = (.5, .5, -.5, -.5)


def identify(position, orientation, fovy):
    if (not math.isclose(fovy, 124.5, abs_tol=1e-5)
            or not any(math.dist(orientation, [sign*x for x in ROTATION]) < 1e-6
                       for sign in (-1, 1))):
        raise ValueError("Unexpected camera rotation or field of view")
    for known in (STOCK, LENS_M):
        if math.dist(position, known) < 1e-6:
            return known
    raise ValueError("Custom camera position, leaving it untouched")


def mounts(twins, pair):
    result = {}
    for role in ROLES:
        sensor, = [s for s in twins.list_sensors(pair[role].uuid) if s["name"] == SENSOR]
        if sensor["type"] != "camera" or sensor["parent_link"] != "camera_link":
            raise ValueError("Unexpected camera mount")
        pose = sensor["pose"]
        result[role] = identify([pose["position"][k] for k in "xyz"],
                                [pose["orientation"][k] for k in "wxyz"],
                                sensor["parameters"]["fovy"])
    return result


def exported_mounts(data):
    verify_export(data)
    model, prefixes = load_scene(BytesIO(data))
    result = {}
    for role, prefix in prefixes.items():
        cam = model.camera(prefix + SENSOR)
        if model.cam_bodyid[cam.id] != model.body(prefix+"camera_link").id:
            raise ValueError("Unexpected camera parent in export")
        result[role] = identify(cam.pos, cam.quat, float(cam.fovy[0]))
    return result


def configure(cw, pair, target=None):
    if target not in (None, STOCK, LENS_M):
        raise ValueError("Unknown camera preset")
    scene = pair["Scout"].environment_uuid
    if pair["Relay"].environment_uuid != scene or pair["Relay"].uuid == pair["Scout"].uuid:
        raise ValueError("Expected distinct twins in one scene")
    expected = mounts(cw.twins, pair)
    data = cw.environments.export_mujoco_scene(scene)
    if exported_mounts(data) != expected:
        raise RuntimeError("Sensor configuration disagrees with exported cameras")
    print("Current camera positions in metres", expected, flush=True)
    if target is None or all(v == target for v in expected.values()):
        return data
    for role in ROLES:
        if expected[role] == target:
            continue
        current = cw.environments.get(scene)
        if (current.name != SCENE or current.has_running_simulation
                or mounts(cw.twins, pair) != expected):
            raise RuntimeError("Scene is busy or configuration changed")
        cw.twins.update_sensor(pair[role].uuid, SENSOR,
                               {"pose": {"position": dict(zip("xyz", target))}})
        expected[role] = target
        if mounts(cw.twins, pair) != expected:
            raise RuntimeError("Camera update not confirmed")
        print(role, "position verified", target, flush=True)
    for _ in range(3):
        data = cw.environments.export_mujoco_scene(scene)
        if exported_mounts(data) == expected:
            print("Both cameras verified in the new Cyberwave export")
            return data
        time.sleep(2)
    raise RuntimeError("Camera settings saved but new export not confirmed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Move the lenses outside the turret")
    mode.add_argument("--restore", action="store_true", help="Restore stock lens coordinates")
    args = parser.parse_args()
    cw = playground_client()
    try:
        space, = cw.workspaces.list()
        pair = prepare(cw, space, cw.assets.get_by_registry_id(ASSET), False, SCENE)
        configure(cw, pair, LENS_M if args.apply else STOCK if args.restore else None)
    finally:
        cw.disconnect()


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        main()
    except Exception as exc:
        from traceback import extract_tb
        print(type(exc).__name__, getattr(exc, "status_code", None),
              [(f.name, f.lineno) for f in extract_tb(exc.__traceback__)])
        raise SystemExit(1) from None
