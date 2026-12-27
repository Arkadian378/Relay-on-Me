"""Inspection 02 geometry shared by the Cyberwave primitives and the local scene."""
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from cyberwave.rest.models.environment_procedural_primitive_create_schema import (
    EnvironmentProceduralPrimitiveCreateSchema as Primitive,
)
from cyberwave.rest.models.position import Position

from relay_on_me import ROOT

SCENE = "Relay on Me - Inspection 02"
ARCHIVE = ROOT / ".dist" / "inspection02.zip"
BASE = (-1.0, 0.25)
PANELS = {"A": (1.5, -3.85), "B": (4.5, -3.85), "C": (7.5, -3.85)}
WALLS = {
    # Centre XY, full width, depth and height in metres.
    "North": (3.75, 1.50, 10.66, 0.16, 1.3),
    "South": (3.75, -4.95, 10.66, 0.16, 1.3),
    "West": (-1.5, -1.725, 0.16, 6.29, 1.3),
    "East": (9.0, -1.725, 0.16, 6.29, 1.3),
    **{f"Divider {i+1}": (x, -3.11, 0.16, 3.52, 1.8)
       for i, x in enumerate((0.0, 3.0, 6.0))},
}


def boxes(walls=WALLS, base=BASE, panels=PANELS):
    """Name, centre XYZ, full XYZ dimensions, colour."""
    for name, (x, y, w, d, h) in walls.items():
        yield name, (x, y, h/2), (w, d, h), "#52677b" if h > 1.5 else "#a5b6c3"
    yield "Base station", (*base, 0.325), (0.38, 0.42, 0.65), "#008b87"
    yield "Base mast", (*base, 0.91), (0.06, 0.06, 0.52), "#244361"
    yield "Base beacon", (*base, 1.23), (0.12, 0.12, 0.10), "#43efca"
    for i, (name, (x, y)) in enumerate(panels.items()):
        color = ("#ec8c1d", "#3676cf", "#a14acf")[i]
        yield f"Panel {name}", (x, y-0.74, 0.575), (0.85, 0.28, 1.15), color
        yield f"Face {name}", (x, y-0.57, 0.47), (0.63, 0.05, 0.58), "#182c46"
        for j in range(3):
            light = "#f13439" if j == i else "#29c89a"
            yield (f"Indicator {name}{j+1}", (x+0.18*(j-1), y-0.515, 0.40),
                   (0.11, 0.05, 0.13), light)


def objects(geometry=None):
    for name, xyz, (w, d, h), color in boxes() if geometry is None else geometry:
        yield Primitive(name=name, template_key="cyberwave/box", position=Position(list(xyz)),
                        fixed_base=True, parameters=dict(color=color, width=w, depth=d, height=h))


def offline_scene(path, geometry=None):
    """Rebuild boxes in memory. An explicit layout replaces exported primitives."""
    data = BytesIO()
    with ZipFile(path) as src, ZipFile(data, "w") as dst:
        scene = ET.fromstring(src.read("mujoco_scene.xml"))
        world = scene.find("worldbody")
        existing = [c for c in world if c.get("name", "").startswith("procedural__")]
        if existing and geometry is None:
            raise ValueError("Expected the original empty Playground export")
        for body in existing:
            world.remove(body)
        for name, pos, size, color in boxes() if geometry is None else geometry:
            body = ET.SubElement(world, "body", name=name, pos=" ".join(map(str, pos)))
            rgb = [v/255 for v in bytes.fromhex(color[1:])]
            ET.SubElement(body, "geom", type="box", size=" ".join(str(s/2) for s in size),
                          rgba=" ".join(map(str, rgb + [1])))
        dst.writestr("mujoco_scene.xml", ET.tostring(scene))
        for key in src.namelist():
            if key != "mujoco_scene.xml":
                dst.writestr(key, src.read(key))
    data.seek(0)
    return data
