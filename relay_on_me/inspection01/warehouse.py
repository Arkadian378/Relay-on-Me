"""Build a separate inspection scene and export it without starting cloud physics."""
import argparse
import logging

from cyberwave.rest.models.environment_procedural_primitive_bulk_create_schema import (
    EnvironmentProceduralPrimitiveBulkCreateSchema as Batch,
)
from cyberwave.rest.models.environment_procedural_primitive_create_schema import (
    EnvironmentProceduralPrimitiveCreateSchema as Primitive,
)
from cyberwave.rest.models.position import Position
from relay_on_me import ROOT
from relay_on_me.diagnostics.playground import ASSET, playground_client, prepare

SCENE = "Relay on Me - Inspection 01"
ARCHIVE = ROOT / ".dist" / "inspection.zip"
BASE = (-1.0, 0.25)
ELBOW = (4.25, -0.75)
POI = (4.25, 3.75)
# Center XY, full width, depth and height, all in metres.
WALLS = {
    "Shield south": (1.0, 1.2, 4.6, 0.16, 1.8),
    "Shield east": (3.22, 2.98, 0.16, 3.4, 1.8),
    "South perimeter": (1.95, -1.65, 6.7, 0.12, 1.0),
    "East perimeter": (5.36, 1.55, 0.12, 6.52, 1.0),
    "North perimeter": (1.95, 4.75, 6.7, 0.12, 1.3),
    "West perimeter": (-1.46, 1.55, 0.12, 6.52, 1.0),
}


def objects():
    def item(name, kind, x, y, z, color, **params):
        return Primitive(name=name, template_key="cyberwave/" + kind,
                         position=Position([x, y, z]), fixed_base=True,
                         parameters=dict(color=color, **params))

    def box(name, x, y, w, d, h, color, bottom=0):
        return item(name, "box", x, y, bottom+h/2, color, width=w, depth=d, height=h)

    for name, dims in WALLS.items():
        yield box(name, *dims, "#52677b" if name.startswith("Shield") else "#a5b6c3")
    yield box("Base station", *BASE, 0.38, 0.42, 0.65, "#008b87")
    yield box("Base mast", *BASE, 0.06, 0.06, 0.52, "#244361", 0.65)
    yield box("Base beacon", *BASE, 0.12, 0.12, 0.10, "#43efca", 1.17)
    yield box("Inspection panel A", 4.25, 4.49, 0.85, 0.28, 1.15, "#ec8c1d")
    yield box("Panel face", 4.25, 4.32, 0.63, 0.05, 0.58, "#182c46", 0.18)
    for i, color in enumerate(("#29c89a", "#f13439", "#29c89a")):
        yield box(f"Indicator {i+1}", 4.07+i*0.18, 4.265, 0.11, 0.05, 0.13, color, 0.40)
    for i in range(2):
        yield item(f"Storage {i+1}", "pallet_rack_array", 0.83, 1.98+1.6*i,
                   0.84, "#216598", bays=2, levels=3, bay_width=1.85, level_height=0.56,
                   depth=0.85, post_width=0.065)


def run(args):
    cw = playground_client()
    try:
        workspace, = cw.workspaces.list()
        beast = cw.assets.get_by_registry_id(ASSET)
        pair = prepare(cw, workspace, beast, args.build or args.preview, SCENE)
        env = pair["Scout"].environment_uuid
        scene = cw.environments.get(env)
        specs = list(objects())
        if args.preview:
            print("Scene fields", list(scene.settings or {}), list(scene.universal_schema or {}))
            for spec in (specs[0], specs[-1]):
                response = cw.api.src_app_api_environments_preview_environment_procedural_primitive(
                    env, spec)
                print(spec.name, response.position, response.size, response.validation_warnings,
                      str(response.compiled)[:400])
            return
        if args.build:
            if (scene.settings or {}).get("procedural_primitives"):
                raise SystemExit("Scene already contains inspection geometry. Use --export.")
            if ARCHIVE.exists():
                raise SystemExit("Local inspection export exists. Check the remote scene first.")
            result = cw.api.src_app_api_environments_create_environment_procedural_primitives_bulk(
                env, Batch(procedural_primitives=specs))
            print("Created", len(result.procedural_primitives), "fixed primitives", flush=True)
        if args.build or args.export:
            data = cw.environments.export_mujoco_scene(env)
            ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
            ARCHIVE.write_bytes(data)
            print("Inspection ZIP:", len(data), "bytes")
    finally:
        cw.disconnect()


if __name__ == "__main__":
    logging.disable(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--preview", action="store_true", help="Set up the two twins and preview geometry")
    group.add_argument("--build", action="store_true", help="Create the inspection layout and export")
    group.add_argument("--export", action="store_true", help="Download the existing scene")
    try:
        run(parser.parse_args())
    except Exception as exc:
        print(type(exc).__name__, getattr(exc, "status", None))
        raise SystemExit(1) from None
