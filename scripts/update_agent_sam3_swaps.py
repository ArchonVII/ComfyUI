"""Add a target-locked SAM3 face swap to the approved 8192 workflows."""

from __future__ import annotations

import argparse
import copy
import json
import os
import tempfile
import uuid
from datetime import datetime
from functools import partial
from pathlib import Path

from build_flux9b_local_identity_i2i_workflow import API_NAME, EDITOR_NAME, Graph, serialize
from head_swap import SAM3_CHECKPOINT


CLOTHES_NAME = "54 - change clothes.json"
EDITOR_NAMES = (EDITOR_NAME, CLOTHES_NAME, "64 - Flux 9B Identity Verified Edit v2.json")
LOCK_TITLE = "Lock face swap to body (SAM3)"
MODE_PORT = "Body-locked swap"
LINK_FIELDS = ("id", "origin_id", "origin_slot", "target_id", "target_slot", "type")

# The order of these widget and socket definitions matches the installed ComfyUI node schemas.
SCHEMAS = {
    "PrimitiveBoolean": ("value:BOOLEAN!", "BOOLEAN:BOOLEAN"),
    "PrimitiveString": ("value:STRING!", "STRING:STRING"),
    "ComfySwitchNode": ("on_false:* on_true:* switch:BOOLEAN", "output:*"),
    "CheckpointLoaderSimple": ("ckpt_name:COMBO!", "MODEL:MODEL CLIP:CLIP VAE:VAE"),
    "CLIPTextEncode": ("clip:CLIP text:STRING!", "CONDITIONING:CONDITIONING"),
    "SAM3_Detect": ("model:MODEL image:IMAGE threshold:FLOAT! refine_iterations:INT! individual_masks:BOOLEAN! conditioning:CONDITIONING", "masks:MASK bboxes:BOUNDING_BOX"),
    "ImageCompositeMasked": ("destination:IMAGE source:IMAGE x:INT! y:INT! resize_source:BOOLEAN! mask:MASK", "IMAGE:IMAGE"),
    "MaskComposite": ("destination:MASK source:MASK x:INT! y:INT! operation:COMBO!", "MASK:MASK"),
}


class ApiGraph:
    def __init__(self, prompt):
        self.prompt = prompt
        self.next_id = max(map(int, prompt))

    def add(self, node_type, title, **inputs):
        self.next_id += 1
        node_id = str(self.next_id)
        self.prompt[node_id] = {
            "class_type": node_type,
            "inputs": {name: list(value) if isinstance(value, tuple) else value for name, value in inputs.items()},
            "_meta": {"title": title},
        }
        return node_id, 0


class EditorIds:
    def __init__(self, workflow):
        sections = [workflow, *workflow["definitions"]["subgraphs"]]
        self.node = max(workflow["last_node_id"], *(n["id"] for graph in sections for n in graph["nodes"]))
        self.link = max(workflow["last_link_id"], *(link["id"] if isinstance(link, dict) else link[0]
                                                    for graph in sections for link in graph["links"]))


class EditorGraph:
    def __init__(self, graph, ids, positions):
        self.graph = graph
        self.ids = ids
        self.positions = iter(positions)
        self.nodes = {node["id"]: node for node in graph["nodes"]}
        self.inner = "inputNode" in graph
        self.links = [[link[k] for k in LINK_FIELDS] for link in graph["links"]] if self.inner else graph["links"]

    def socket_links(self, node, slot, *, source):
        if node == -10:
            return self.graph["inputs"][slot]["linkIds"]
        if node == -20:
            return self.graph["outputs"][slot]["linkIds"]
        field = "outputs" if source else "inputs"
        socket = self.nodes[node][field][slot]
        if source:
            if socket.get("links") is None:
                socket["links"] = []
            return socket["links"]
        return socket

    def connect(self, origin, target, slot, kind):
        self.ids.link += 1
        link = [self.ids.link, *origin, target, slot, kind]
        self.links.append(link)
        self.socket_links(*origin, source=True).append(link[0])
        port = self.socket_links(target, slot, source=False)
        if target == -20:
            port.append(link[0])
        else:
            port["link"] = link[0]

    def replace_origin(self, link, origin):
        self.socket_links(*link[1:3], source=True).remove(link[0])
        self.socket_links(*origin, source=True).append(link[0])
        link[1:3] = origin

    def incoming(self, node, name):
        socket = next(i for i in self.nodes[node]["inputs"] if i["name"] == name)
        link = next(link for link in self.links if link[0] == socket["link"])
        return tuple(link[1:3])

    def add(self, node_type, title, **values):
        schema, output_schema = SCHEMAS[node_type]
        inputs = []
        widgets = []
        for field in schema.split():
            name, kind = field.split(":")
            widget = kind.endswith("!")
            inputs.append((name, kind.rstrip("!"), widget, name in {"on_false", "on_true", "conditioning", "mask"}))
            if widget:
                widgets.append(values[name])
        outputs = tuple(tuple(field.split(":")) for field in output_schema.split())
        size = (300, 128) if node_type != "PrimitiveBoolean" else (290, 70)
        result = Graph().add(node_type, title=title, pos=next(self.positions), inputs=tuple(inputs),
                             outputs=outputs, widgets=widgets, size=size)
        self.ids.node += 1
        node_id = self.ids.node
        result["id"] = node_id
        result["order"] = len(self.nodes)
        self.graph["nodes"].append(result)
        self.nodes[node_id] = result
        for slot, (name, kind, widget, _) in enumerate(inputs):
            if not widget:
                self.connect(values[name], node_id, slot, kind)
        return node_id, 0

    def add_mode_port(self, host, outer, mode):
        slot = len(self.graph["inputs"])
        port_id = str(uuid.uuid5(uuid.UUID(self.graph["id"]), MODE_PORT))
        self.graph["inputs"].append({"id": port_id, "name": MODE_PORT,
                                     "type": "BOOLEAN", "linkIds": [], "pos": [-100, 100 + slot * 24]})
        self.graph["inputNode"]["bounding"][3] = max(self.graph["inputNode"]["bounding"][3], (slot + 1) * 24)
        outer.nodes[host]["inputs"].append({"name": MODE_PORT, "type": "BOOLEAN", "link": None})
        outer.connect(mode, host, slot, "BOOLEAN")
        return -10, slot

    def finish(self):
        if self.inner:
            self.graph["links"] = [dict(zip(LINK_FIELDS, link)) for link in self.links]
            self.graph["state"].update(lastNodeId=self.ids.node, lastLinkId=self.ids.link)
        else:
            self.graph.update(last_node_id=self.ids.node, last_link_id=self.ids.link)


def switch(graph, title, mode, off, on):
    return graph.add("ComfySwitchNode", title, switch=mode, on_false=off, on_true=on)


def route_mode(graph, dedicated, enabled):
    lock = graph.add("PrimitiveBoolean", LOCK_TITLE, value=True)
    off = graph.add("PrimitiveBoolean", "Off", value=False)
    donor_mode = switch(graph, "Lock only when using Image 2", dedicated, off, lock)
    return switch(graph, "Enable body-locked swap", enabled, off, donor_mode)


def masked_transfer(graph, mode, base, transfer, old_mask_mode):
    landmark = graph.add("PrimitiveString", "Use landmarks before SAM3", value="Landmark feather")
    mask_mode = switch(graph, "Pick the transfer mask method", mode, old_mask_mode, landmark)
    loader = graph.add("CheckpointLoaderSimple", "Load SAM3 for the body photo", ckpt_name=SAM3_CHECKPOINT)
    clip = graph.add("CLIPTextEncode", "Find the face on the body photo", clip=(loader[0], 1), text="face, human head")
    mask = graph.add("SAM3_Detect", "Mask the body face with SAM3", model=loader, image=base,
                     threshold=0.5, refine_iterations=2, individual_masks=False, conditioning=clip)
    composite = graph.add("ImageCompositeMasked", "Apply the swap only within the SAM3 mask", destination=base,
                          source=transfer, mask=mask, x=0, y=0, resize_source=False)
    intersection = graph.add("MaskComposite", "Preview the transferred area inside SAM3", destination=(transfer[0], 1),
                             source=mask, x=0, y=0, operation="multiply")
    output = switch(graph, "Choose the face composite", mode, transfer, composite)
    effective_mask = switch(graph, "Choose the final identity mask", mode, (transfer[0], 1), intersection)
    return output, effective_mask, mask_mode


def make_clothes_loras_optional(graph):
    loaders = [graph.nodes.get(node_id, {}) for node_id in (16, 17)]
    if not all(node.get("type") == "LoraLoaderModelOnly" for node in loaders):
        return
    first, second = loaders
    incoming = next(link for link in graph.links if link[3:5] == [16, 0])
    chained = next(link for link in graph.links if link[1:5] == [16, 0, 17, 0])
    graph.replace_origin(chained, tuple(incoming[1:3]))
    graph.socket_links(*incoming[1:3], source=True).remove(incoming[0])
    graph.links.remove(incoming)
    graph.graph["nodes"].remove(first)
    del graph.nodes[16]
    # The optional loader reuses these selections when the files are available and skips missing files.
    second["type"] = "Power Lora Loader (rgthree)"
    second["title"] = "Optional look and skin LoRAs"
    second["properties"] = {"Node name for S&R": second["type"]}
    second["inputs"] = [second["inputs"][0], {"name": "clip", "type": "CLIP", "link": None}]
    second["outputs"].append({"name": "CLIP", "type": "CLIP", "slot_index": 1, "links": []})
    second["widgets_values"] = [dict(on=True, lora=node["widgets_values"][0], strength=node["widgets_values"][1])
                                for node in loaders]


def update_api(prompt):
    result = copy.deepcopy(prompt)
    if any(node.get("_meta", {}).get("title") == LOCK_TITLE for node in result.values()):
        return result
    graph = ApiGraph(result)
    transfer = result["55"]["inputs"]
    if result["55"]["class_type"] != "ArchLocalFaceIdentityTransfer" or transfer["target_image"] != ["52", 0]:
        raise ValueError("Unexpected identity transfer wiring in the Flux API workflow.")
    mode = route_mode(graph, ("6", 0), ("8", 0))
    base = switch(graph, "Use the original body as the swap target", mode, ("52", 0), ("1", 0))
    final, mask, mask_mode = masked_transfer(graph, mode, base, ("55", 0), tuple(transfer["mask_mode"]))
    transfer.update(target_image=list(base), mask_mode=list(mask_mode))
    result["53"]["inputs"]["images"] = list(base)
    result["58"]["inputs"].update(base_image=list(base), generated_image=list(final))
    result["59"]["inputs"].update(image=list(final), face_mask=list(mask))
    return result


def update_editor(workflow, *, optional_loras=False):
    result = copy.deepcopy(workflow)
    if any(node.get("title") == LOCK_TITLE for node in result["nodes"]):
        return result
    ids = EditorIds(result)
    outer = EditorGraph(result, ids, [(0, 487), (1450, 1130), (1450, 1210), (1450, 1290)])
    templates = {item["id"]: item for item in result["definitions"]["subgraphs"]}
    mode = route_mode(outer, (6, 0), (8, 0))
    for node_id in (mode[0] - 2, mode[0] - 1, mode[0]):
        outer.nodes[node_id]["flags"]["collapsed"] = True
    outer.nodes[53]["title"] = "Save base image"
    note = outer.nodes[62]["widgets_values"]
    note[0] = (
        "**Body-locked SAM3 swap**\n\nSelect Image 2 as the identity and leave **Lock face swap to body (SAM3)** "
        "on. The final face is aligned on Image 1. Turn the lock off to finish a Flux edit.\n\n" + note[0]
    )

    prompt = EditorGraph(templates[outer.nodes[68]["type"]], ids, [(2500, 450), (2860, 450)])
    if optional_loras:
        make_clothes_loras_optional(prompt)
    prompt_mode = prompt.add_mode_port(68, outer, mode)
    prompt_link = next(link for link in prompt.links if link[3] == 66)
    message = prompt.add("PrimitiveString", "Explain the body-locked swap", value="Body-locked swap uses Image 1 and Image 2.")
    prompt_output = switch(prompt, "Show the active edit instructions", prompt_mode, tuple(prompt_link[1:3]), message)
    prompt.replace_origin(prompt_link, prompt_output)

    gen = EditorGraph(templates[outer.nodes[69]["type"]], ids, [(6700, 500)])
    gen_mode = gen.add_mode_port(69, outer, mode)
    source_slot = next(i for i, port in enumerate(outer.nodes[69]["inputs"]) if port["name"].startswith("1 - Main I2I image"))
    raw_links = [link for link in gen.links if link[1:3] == [52, 0]]
    if not raw_links or gen.nodes[52]["type"] != "VAEDecode":
        raise ValueError("Unexpected decoded image wiring in the Flux workflow.")
    base = switch(gen, "Use the original body as the swap target", gen_mode, (52, 0), (-10, source_slot))
    for link in raw_links:
        gen.replace_origin(link, base)
    gen.nodes[54]["title"] = "Preview geometry used for the identity finish"

    finish = EditorGraph(templates[outer.nodes[70]["type"]], ids,
                         [(0, 590), (520, 590), (0, 820), (520, 820), (1040, 820), (1560, 820),
                          (1560, 1030), (2080, 820), (2080, 1030)])
    finish_mode = finish.add_mode_port(70, outer, mode)
    target = finish.incoming(55, "target_image")
    old_mode = finish.incoming(55, "mask_mode")
    old_links = list(finish.links)
    final, mask, mask_mode = masked_transfer(finish, finish_mode, target, (55, 0), old_mode)
    for link in old_links:
        if link[1:3] == [55, 0]:
            finish.replace_origin(link, final)
        elif link[1:3] == [55, 1]:
            finish.replace_origin(link, mask)
        elif link[3] == 55 and finish.nodes[55]["inputs"][link[4]]["name"] == "mask_mode":
            finish.replace_origin(link, mask_mode)

    for section in (prompt, gen, finish, outer):
        section.finish()
    return result


def workflow_updates():
    pairs = [(Path("workflows/agent") / name, partial(update_editor, optional_loras=name == CLOTHES_NAME))
             for name in EDITOR_NAMES]
    pairs.append((Path("api_workflows/agent") / API_NAME, update_api))
    return pairs


def stage_workflows(user: Path, destination: Path) -> list[Path]:
    results = []
    for relative, update in workflow_updates():
        source = user / "default" / relative
        data = json.loads(source.read_text(encoding="utf-8-sig"))
        output = destination / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(serialize(update(data)))
        results.append(relative)
    return results


def install_workflows(user: Path, staged: Path, backup: Path) -> None:
    pairs = workflow_updates()
    paths = [relative for relative, _ in pairs]
    originals = {}
    updates = {}
    for relative, transform in pairs:
        original = (user / "default" / relative).read_bytes()
        update = (staged / relative).read_bytes()
        if json.loads(update) != transform(json.loads(original.decode("utf-8-sig"))):
            raise ValueError(f"The staged workflow no longer matches the live file: {relative.name}")
        saved = backup / relative
        saved.parent.mkdir(parents=True, exist_ok=True)
        with saved.open("xb") as stream:
            stream.write(original)
        originals[relative] = original
        updates[relative] = update

    def temporary_copy(target, data):
        with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".sam3.tmp", delete=False) as stream:
            stream.write(data)
            return Path(stream.name)

    temporary = {}
    installed = []
    try:
        for relative in paths:
            target = user / "default" / relative
            temporary[relative] = temporary_copy(target, updates[relative])
        for relative in paths:
            target = user / "default" / relative
            if target.read_bytes() != originals[relative]:
                raise ValueError(f"The live workflow changed after backup: {relative.name}")
            os.replace(temporary[relative], target)
            installed.append(relative)
    except (OSError, ValueError):
        for relative in reversed(installed):
            target = user / "default" / relative
            if target.read_bytes() == updates[relative]:
                restore = temporary_copy(target, originals[relative])
                try:
                    os.replace(restore, target)
                finally:
                    restore.unlink(missing_ok=True)
        raise
    finally:
        for pending in temporary.values():
            pending.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("user", type=Path, help="ComfyUI runtime user directory")
    parser.add_argument("stage", type=Path, help="Separate directory for the four candidate workflows")
    parser.add_argument("--apply", action="store_true", help="Install the staged copies with a timestamped local backup")
    args = parser.parse_args()
    if args.apply:
        backup = args.user.parent / "deployment-backups" / f"sam3-agent-swaps-{datetime.now():%Y%m%d-%H%M%S}"
        install_workflows(args.user, args.stage, backup)
    else:
        stage_workflows(args.user, args.stage)


if __name__ == "__main__":
    main()
