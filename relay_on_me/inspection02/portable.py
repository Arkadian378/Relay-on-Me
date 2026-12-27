"""An asset-free MuJoCo rig for trying released policies, separate from the benchmark."""
from xml.etree import ElementTree as ET

import mujoco as mj

from relay_on_me.local_motion import RADIUS, ROLES


def numbers(values):
    return " ".join(map(str, values))


def portable_scene(layout):
    """Reuse the inspection geometry with two simple four-wheel carts."""
    scene = ET.Element("mujoco", model="Portable Inspection 02")
    visual = ET.SubElement(scene, "visual")
    ET.SubElement(visual, "global", offwidth="640", offheight="480")
    world = ET.SubElement(scene, "worldbody")
    drives = ET.SubElement(scene, "actuator")
    floor = ET.SubElement(world, "body", name="cyberwave_ground_plane")
    ET.SubElement(floor, "geom", type="plane", size="12 12 0.1", rgba=".24 .27 .32 1")
    for _, pos, size, color in layout.boxes:
        rgb = [v / 255 for v in bytes.fromhex(color[1:])]
        ET.SubElement(world, "geom", type="box", pos=numbers(pos),
                      size=numbers(v/2 for v in size), rgba=numbers([*rgb, 1]))

    prefixes = {role: role + "__" for role in ROLES}
    for role, prefix in prefixes.items():
        color = ".8 .1 .2 1" if role == "Scout" else ".1 .35 .8 1"
        body = ET.SubElement(world, "body", name=prefix+"base_footprint", pos="0 0 .071")
        ET.SubElement(body, "freejoint", name=prefix+"spawn")
        ET.SubElement(body, "geom", type="box", size=".105 .065 .028", mass="1", rgba=color)
        mast = ET.SubElement(body, "body", name=prefix+"camera_link", pos=".016 0 .14")
        ET.SubElement(mast, "camera", name=prefix+"front_camera", fovy="124.5",
                      xyaxes="0 -1 0 0 0 1")
        for i in range(4):
            x, y = (.078 if i % 2 else -.078), (.084 if i < 2 else -.084)
            wheel = ET.SubElement(body, "body", pos=numbers([x, y, -.03]))
            joint = prefix + str(i)
            ET.SubElement(wheel, "joint", name=joint, axis="0 1 0", armature=".00015")
            ET.SubElement(wheel, "geom", type="cylinder", size=f"{RADIUS} .015",
                          quat="1 1 0 0", mass=".055", friction=".9 .005 .0001", group="3")
            ET.SubElement(drives, "velocity", name=f"{role}_drive_{i}", joint=joint,
                          kv=".1", forcerange="-.16 .16")
    return mj.MjModel.from_xml_string(ET.tostring(scene, encoding="unicode")), prefixes
