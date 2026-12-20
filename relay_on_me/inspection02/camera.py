"""Reproduce the Beast self-occlusion and check the local Inspection 02 fix."""
import json
from datetime import datetime, timezone

import mujoco as mj
import numpy as np

from relay_on_me import ROOT
from relay_on_me.inspection02.physics import configure_drive
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.local_motion import capture, load_scene, steer

# camera_link is 16 mm forward and 188 mm above base_link at neutral pan/tilt.
# The turret mesh reaches x=62.2 mm. Place the virtual lens at x=70 mm,
# z=190 mm while keeping the exported orientation and 124.5 degree vertical FOV.
LENS_M = (0.054, 0.0, 0.002)
NEAR_M = 0.005


def _render_settings(model):
    # Default near clipping scales with scene extent (172 mm in this export),
    # which conceals the obstructing mesh and other nearby objects.
    model.vis.map.znear = NEAR_M / model.stat.extent
    model.vis.headlight.ambient[:] = 0.55
    model.vis.headlight.diffuse[:] = 0.68


def configure_camera(model, prefixes):
    """Apply the local mount to both rovers before mj_forward or mj_step."""
    _render_settings(model)
    for prefix in prefixes.values():
        camera = model.camera(prefix + "front_camera")
        if model.cam_bodyid[camera.id] != model.body(prefix + "camera_link").id:
            raise ValueError("Unexpected Beast camera mount. Check the export.")
        camera.pos[:] = LENS_M


def inspection_frame(renderer, data, prefix):
    """Settle the camera without advancing physics before encoding a V2 payload."""
    renderer.update_scene(data, camera=prefix + "front_camera")
    renderer.render()
    return capture(renderer, data, prefix)


def self_pixels(renderer, model, data, prefix):
    """Count pixels belonging to any part of the rover carrying this camera."""
    renderer.enable_segmentation_rendering()
    try:
        renderer.update_scene(data, camera=prefix + "front_camera")
        ids, types = renderer.render().transpose(2, 0, 1)
        geoms = ids[types == mj.mjtObj.mjOBJ_GEOM]
        roots = model.body_rootid[model.geom_bodyid[geoms]]
        return int(np.count_nonzero(roots == model.body(prefix + "base_footprint").id))
    finally:
        renderer.disable_segmentation_rendering()


def diagnose(folder):
    """Compare mounts at identical poses and verify a new frame after driving."""
    model, prefixes = load_scene(ARCHIVE)
    configure_drive(model)
    data = mj.MjData(model)
    steps = round(1 / model.opt.timestep)
    mj.mj_step(model, data, nstep=steps)
    mj.mj_forward(model, data)
    report = dict(near_m=NEAR_M, resolution=[640, 480], rovers={})
    _render_settings(model)
    with mj.Renderer(model, height=480, width=640) as renderer:
        for stage in ("before", "after"):
            if stage == "after":
                configure_camera(model, prefixes)
                mj.mj_forward(model, data)
            for role, prefix in prefixes.items():
                camera = data.camera(prefix + "front_camera")
                rover = report["rovers"].setdefault(role, {})
                rover[stage] = dict(
                    self_pixels=self_pixels(renderer, model, data, prefix),
                    camera_xyz_m=camera.xpos.tolist(),
                    forward=(-camera.xmat.reshape(3, 3)[:, 2]).tolist(),
                    footprint_z_m=float(data.body(prefix + "base_footprint").xpos[2]),
                    chassis_z_m=float(data.body(prefix + "base_link").xpos[2]),
                )
                (folder/f"{role}_{stage}.jpg").write_bytes(capture(renderer, data, prefix))

        initial = data.time
        for role in prefixes:
            steer(data, role, 0.20)
        mj.mj_step(model, data, nstep=steps//2)
        mj.mj_forward(model, data)
        for role, prefix in prefixes.items():
            steer(data, role, 0)
            frame = capture(renderer, data, prefix)
            (folder/f"{role}_moving.jpg").write_bytes(frame)
            report["rovers"][role]["moving"] = dict(
                elapsed_s=data.time-initial,
                changed=frame != (folder/f"{role}_after.jpg").read_bytes(),
                self_pixels=self_pixels(renderer, model, data, prefix),
            )
    (folder/"report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / ".dist" / "runs" / f"camera-{stamp}"
    output.mkdir(parents=True)
    print(output)
    for name, result in diagnose(output)["rovers"].items():
        print(name, result)
        if (result["after"]["self_pixels"] or result["moving"]["self_pixels"]
                or not result["moving"]["changed"]):
            raise RuntimeError(f"{name} camera check failed")
