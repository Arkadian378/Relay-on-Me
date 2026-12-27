"""Translate validated dashboard layouts into Cyberwave scene resources."""
import hashlib
import json
import math
import re

from relay_on_me.diagnostics.playground import ASSET, PROJECT, playground_client
from .sync import Batch, verify_export
from .warehouse import objects


def geometry_id(layout):
    """Identify physical resources independently of radio settings and favorite names."""
    def coords(values):
        return [float(v) if v else 0. for v in values]
    parts = sorted((coords(pos), coords(size), color) for _, pos, size, color in layout.boxes)
    starts = {role: coords(pose) for role, pose in layout.spawns.items()}
    raw = json.dumps([ASSET, parts, starts], sort_keys=True, allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def scene_plan(layout):
    twins = {}
    for role, (x, y, yaw) in layout.spawns.items():
        twins[role] = dict(name=role, position_x=x, position_y=y, position_z=.05,
                           rotation_w=math.cos(yaw/2), rotation_x=0., rotation_y=0.,
                           rotation_z=math.sin(yaw/2), fixed_base=False)
    return twins, list(objects(layout.boxes))


class PublicationError(Exception):
    """Only these messages may be forwarded to the local UI."""


def _validate_twins(items, env, asset, expected):
    found = set()
    ids = set()
    for twin in items:
        if (twin.name in found or twin.uuid in ids or twin.name not in expected
                or twin.environment_uuid != env or twin.asset_uuid != asset or twin.fixed_base):
            raise PublicationError("Unexpected twins in the environment. Check the scene in Cyberwave.")
        values = expected[twin.name]
        rotation = ["rotation_"+axis for axis in "wxyz"]
        if (any(abs(getattr(twin, k)-values[k]) > 1e-5 for k in ("position_x","position_y","position_z"))
                or not any(all(abs(getattr(twin, k)-sign*values[k]) < 1e-5 for k in rotation)
                           for sign in (-1, 1))):
            raise PublicationError("A rover start was changed in Cyberwave. No overwrite attempted.")
        found.add(twin.name)
        ids.add(twin.uuid)
    return found


def _scene(cw, project, uuid, marker):
    scene = cw.environments.get(uuid)
    if scene.project_uuid != project or scene.description != marker:
        raise PublicationError("The scene does not belong to this dashboard layout.")
    if scene.has_running_simulation:
        raise PublicationError("Simulation running. Stop it in Cyberwave before verifying this scene.")
    return scene


def _check_parts(parts, expected):
    if len(parts) != len(expected):
        raise PublicationError("The number of objects has changed. Check the scene in Cyberwave.")
    for part in parts:
        if (part.get("template_key") != "cyberwave/box" or not part.get("fixed_base")
                or not part.get("visible", True)):
            raise PublicationError("Unexpected object in Cyberwave. Check the scene before retrying.")
    def colors(rows):
        return sorted((p["name"], p["parameters"]["color"].lower()) for p in rows)
    if colors(parts) != colors([obj.to_dict() for obj in expected]):
        raise PublicationError("Object names or colors have changed in Cyberwave.")


def published_pair(cw, workspace, layout, publication):
    """Resolve an existing editor scene without creating or replacing anything."""
    ident = geometry_id(layout)
    if (layout.spec["version"] != 2 or layout.spec["split"] != "custom"
            or publication.get("status") != "verified" or publication["geometry_id"] != ident):
        raise PublicationError("Choose a verified custom V2 map.")
    project, = [p for p in cw.projects.list(workspace_id=workspace.uuid) if p.name == PROJECT]
    marker = f"Relay on Me dashboard geometry {ident}"
    match, = [s for s in cw.environments.list(project_id=project.uuid) if s.description == marker]
    scene = _scene(cw, project.uuid, match.uuid, marker)
    if publication["url"] != "https://cyberwave.com/"+(scene.slug or "environments/"+scene.uuid):
        raise PublicationError("Scene link changed. Verify again.")
    twins, objects = scene_plan(layout)
    _check_parts((scene.settings or {}).get("procedural_primitives", []), objects)
    items = cw.twins.list(environment_id=scene.uuid)
    asset = cw.assets.get_by_registry_id(ASSET)
    if _validate_twins(items, scene.uuid, asset.uuid, twins) != set(twins):
        raise PublicationError("Missing rover. Verify again.")
    return {t.name: t for t in items}


def publish_scene(cw, layout, progress):
    """Create missing resources only in a tagged scene. Verify the resulting ZIP in memory."""
    ident = geometry_id(layout)
    marker = f"Relay on Me dashboard geometry {ident}"
    spec = layout.spec
    title = spec["family"].replace("_", " ").title()
    shape = spec.get("shape", "lanes").upper()
    name = f"Relay on Me - {title} {shape} {spec['seed']} - {ident}"
    twins, objects = scene_plan(layout)
    progress("Checking the Cyberwave project")
    spaces = cw.workspaces.list()
    if len(spaces) != 1:
        raise PublicationError("Use a Cyberwave key scoped to one workspace.")
    projects = [p for p in cw.projects.list(workspace_id=spaces[0].uuid) if p.name == PROJECT]
    if len(projects) != 1:
        raise PublicationError("Expected one Relay on Me project in this workspace.")
    project = projects[0].uuid
    asset = cw.assets.get_by_registry_id(ASSET).uuid
    matches = [s for s in cw.environments.list(project_id=project)
               if s.description == marker or s.name == name or s.name.endswith(" - "+ident)]
    if len(matches) > 1:
        raise PublicationError("Multiple matching scenes found. Check the project before retrying.")
    if not matches:
        progress("Creating the environment")
        target = cw.environments.create(name=name, project_id=project, description=marker)
    else:
        target = matches[0]
    env = target.uuid
    scene = _scene(cw, project, env, marker)
    parts = (scene.settings or {}).get("procedural_primitives", [])
    if parts:
        _check_parts(parts, objects)
    existing = _validate_twins(cw.twins.list(environment_id=env), env, asset, twins)
    for role, params in twins.items():
        if role not in existing:
            progress(f"Adding {role}")
            cw.twins.create(environment_id=env, asset_id=asset, **params)
    if not parts:
        progress(f"Adding {len(objects)} fixed objects")
        scene = _scene(cw, project, env, marker)
        if not (scene.settings or {}).get("procedural_primitives"):
            cw.api.src_app_api_environments_create_environment_procedural_primitives_bulk(
                env, Batch(procedural_primitives=objects))
    progress("Verifying both rovers and geometry in the MuJoCo export")
    scene = _scene(cw, project, env, marker)
    _check_parts((scene.settings or {}).get("procedural_primitives", []), objects)
    if _validate_twins(cw.twins.list(environment_id=env), env, asset, twins) != set(twins):
        raise PublicationError("Both rover starts could not be verified. Retry after synchronization.")
    data = cw.environments.export_mujoco_scene(env)
    try:
        verify_export(data, layout)
    except (ValueError, RuntimeError) as exc:
        raise PublicationError("The exported geometry or rover poses differ from the editor.") from exc
    slug = scene.slug or "environments/"+env
    if not re.fullmatch(r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)+", slug):
        raise PublicationError("Unexpected Cyberwave environment URL.")
    return dict(geometry_id=ident, name=scene.name, url="https://cyberwave.com/"+slug,
                objects=len(objects), reused=bool(matches and parts and len(existing)==2))


def publish(layout, progress):
    try:
        client = playground_client()
    except SystemExit as exc:
        raise PublicationError("Set CYBERWAVE_API_KEY in the local .env file.") from exc
    try:
        return publish_scene(client, layout, progress)
    finally:
        client.disconnect()
