"""Lets an AI assistant work on the open drawing, over MCP (Model Context Protocol) at /mcp.

The drawing lives in the browser window, so the window does the work: while it's open it keeps asking here for the
next request, and app/web/assistant.js carries it out. No tool saves a file, changes a material, or touches the practice cutter.
The only thing one can do at the real cutter is open and close the gas valve.
"""
import json
import math
import threading
import time
from collections import deque

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
ABOUT = """SheetCut plans cuts for an xTool MetalFab laser cutter. You are working on the drawing open in the user's window; they see each change, \
and each is one Undo step. All sizes are millimeters in bed coordinates: X 0-610 left to right, Y 0-610 from the BACK of the bed to the FRONT (Y down on screen). \
Outlines on cut layers are cut through: holes and parts are told apart by nesting, and kerf and lead-ins are added for you, so draw true sizes. \
Start with get_status. After editing, run check_job, and look with get_picture. You can't save, load or start a job: the user does that. \
You can't know whether a setting is safe or cuts well. Only locked materials are tested; tell the user about any cut setting you changed."""

NUM, TEXT, YES = {"type": "number"}, {"type": "string"}, {"type": "boolean"}
IDS = {"type": "array", "items": {"type": "integer"}, "minItems": 1, "maxItems": 20000, "description": "Shape ids from get_shapes"}
SIDE = {"type": "string", "enum": ["auto", "inside", "outside", "line"], "description": "Side of the line to cut on. auto: holes inside, parts outside"}


def no(lo, hi, about="", kind="number"):
    return {"type": kind, "minimum": lo, "maximum": hi, **({"description": about} if about else {})}


def one(*of, about=""):
    return {"type": "string", "enum": list(of), **({"description": about} if about else {})}


def words(about, most=200):
    return {"type": "string", "maxLength": most, "description": about}


def tool(name, about, props=None, need=(), reads=False, removes=False):
    return dict(name=name, description=about, inputSchema=dict(type="object", properties=props or {}, required=list(need), additionalProperties=False),
                annotations=dict(readOnlyHint=reads, destructiveHint=removes, openWorldHint=False))


LAYER = words("Layer id from get_layers. Left out: the layer the user is drawing on")
POS = no(-10000, 10000)
CUTTING = dict(speed=no(1, 400, "mm/s"), power=no(1, 100, "%"), height=no(0.1, 20, "Nozzle height, mm"), kerf=no(0, 2, "Slot width, mm"),
               lead=no(0, 20, "Lead-in, mm"),
               lead_shape=one("straight", "curved", about="curved runs smoothly onto the line on holes and round parts"), start=one("corner", "side"), side=SIDE, tabs=no(0, 50, "Tabs per part", "integer"), tab_size=no(0.05, 20), overcut=no(0, 20), lead_out=no(0, 20, "Run-on into the scrap after the cut closes, mm"),
               corner_power=no(0, 100, "Laser power near sharp corners, where the head slows, %: 10 to 100, or 0 for off"))
TOOLS = [
    tool("get_status", "The open drawing, bed and stock size, metal already cut out, selection, and what must be set by hand at the machine.", reads=True),
    tool("get_layers", "Layers with their cut settings, in cutting order, and the materials to choose from. Locked materials are the tested ones.", reads=True),
    tool("get_shapes", "Shapes with id, kind, layer, group and bounding box. A part's holes are separate shapes.",
         dict(ids=IDS, layer=words("Only this layer id"), selected={**YES, "description": "Only what the user has selected"}, offset=no(0, 1e6, kind="integer"), limit=no(1, 500, "Default 100", "integer")), reads=True),
    tool("export_shapes", "Shapes as one SVG, in millimeters. To edit an outline: export, change it, import_drawing in the same place, delete the original.", dict(ids=IDS), ["ids"], reads=True),
    tool("get_picture", "An image of the bed: bed snapshot (from the cutter's camera), earlier cuts, drawing, and, if the job passes its check, the laser path in green and jogs in dashed magenta, unless the user has hidden them.",
         dict(x=no(0, 610), y=no(0, 610), w=no(1, 610), h=no(1, 610)), reads=True),
    tool("check_job", "Builds the cutting file in memory and reports problems, warnings, cut length and estimated time. Saves nothing.", reads=True),
    tool("find_fonts", "Installed fonts whose name contains some text.", dict(name=words("Part of the name")), ["name"], reads=True),
    tool("add_shapes", "Draws shapes. rect and ellipse take w and h; polygon and star take diameter and count; path takes points. For curves use import_drawing.",
         dict(layer=LAYER, group={**YES, "description": "Group them, so they move together"}, shapes=dict(type="array", minItems=1, maxItems=2000, items=dict(
             type="object", required=["kind"], additionalProperties=False, properties=dict(
                 kind=one("rect", "ellipse", "polygon", "star", "path"), cx={**POS, "description": "Center X"}, cy={**POS, "description": "Center Y"}, w=no(0.01, 610), h=no(0.01, 610),
                 radius=no(0, 305, "Corner radius of a rect"), diameter=no(0.01, 1000, "Across the points"), count=no(3, 200, "Sides, or star points", "integer"),
                 inner=no(0.02, 1, "Star's inner size as a fraction; default 0.5"), rotate=no(-360, 360, "Degrees clockwise"),
                 points=dict(type="array", minItems=2, maxItems=20000, items=dict(type="array", items=POS, minItems=2, maxItems=2), description="[[x, y], ...] on the bed"),
                 closed={**YES, "description": "path only; default true"}, side=SIDE)))), ["shapes"]),
    tool("add_text", "Adds text as outlines, centered at cx, cy. Text cut as holes loses the middles of O and A unless bridge is set.",
         dict(text=words("The words", 2000), cx=POS, cy=POS, size=no(0.5, 600, "Capital height, mm"), font=words("From find_fonts; default Arial"), align=one("left", "center", "right"), spacing=no(-50, 200),
              line=no(0.3, 10, "Line spacing; default 1.2"), bend=no(-350, 350, "Degrees round a circle"), bridge=no(0, 20, "Stencil bridge width, mm"), layer=LAYER), ["text", "cx", "cy", "size"]),
    tool("import_drawing", "Adds an SVG or DXF given as text. Placed at its own coordinates unless cx and cy are given.",
         dict(format=one("svg", "dxf"), text=words("The file's contents", 20_000_000), units=one("mm", "cm", "in", "px", about="Needed when the file doesn't say"), cx={**POS, "description": "Center X"}, cy={**POS, "description": "Center Y"},
              width=no(0.01, 610, "Scale it to this width"), group={**YES, "description": "Default true"}, layer=LAYER), ["format", "text"]),
    tool("transform_shapes", "Resizes, flips, turns, then moves shapes together, about their shared center. Include a part's holes. With only one of width and height, proportions are kept.",
         dict(ids=IDS, width=no(0.01, 610), height=no(0.01, 610), flip=one("left-right", "back-front"), rotate=no(-360, 360, "Degrees clockwise"), dx=POS, dy=POS,
              cx={**POS, "description": "Move the center to this X"}, cy={**POS, "description": "Move the center to this Y"}), ["ids"]),
    tool("copy_shapes", "Makes a grid of copies. columns and rows count the original.",
         dict(ids=IDS, columns=no(1, 3000, kind="integer"), rows=no(1, 3000, kind="integer"), gap_x=no(-610, 610, "Between copies, mm; default 3. Exactly the layer's kerf makes straight sides share one cut"), gap_y=no(-610, 610, "Default 3")), ["ids", "columns", "rows"]),
    tool("delete_shapes", "Deletes shapes.", dict(ids=IDS), ["ids"], removes=True),
    tool("set_shapes", "Moves shapes to another layer, or sets which side of the line they are cut on.", dict(ids=IDS, layer=words("Layer id"), side=SIDE), ["ids"]),
    tool("combine_shapes", "Replaces closed shapes with one: weld them, subtract the others from the first, or keep the overlap.", dict(ids=IDS, how=one("union", "subtract", "intersect", "exclude")), ["ids", "how"], removes=True),
    tool("fit_on_stock", "Packs parts onto the metal that's left, clear of earlier cuts and other shapes. Shapes in a group, or inside one another, stay together. Can take a minute.",
         dict(ids=IDS, gap=no(0, 100, "Between parts; default 3"), margin=no(0, 100, "To edges and old cuts; default 4"), turns=one("none", "half", "quarter", "any"),
              corner=one("front-left", "front-right", "back-left", "back-right"), copies=no(1, 3000, "Of each part; default 1", "integer"), fill={**YES, "description": "As many copies as fit"}, share={**YES, "description": "Copies of one part, one kerf apart, so sides that touch are cut once"}), ["ids"]),
    tool("add_layer", "Adds a cut layer, with the settings of another if like is given.", dict(name=words("Name", 40), like=words("Layer id to copy settings from")), ["name"]),
    tool("update_layer", "Changes one cut layer. Changing material resets its numbers. Speed, power, height and kerf of a locked material are refused. The user must review any change before cutting.",
         dict(layer=words("Layer id"), name=words("Name", 40), material=words("Material id from get_layers"), on={**YES, "description": "Whether it is cut"}, **CUTTING), ["layer"]),
    tool("gas_valve", "Opens or closes the cutter's gas valve, so the user can set the regulator while gas flows. It closes by itself after a minute. Open it only when the user asks. Without `open` it only reads the pressure.",
         dict(open=YES)),
    tool("undo", "Takes back your own last change. Refused if the user has changed something since."),
]
BY_NAME = {t["name"]: t for t in TOOLS}


def wrong(v, s, at="arguments"):
    """What's wrong with a value, by the parts of JSON Schema used above; None if nothing."""
    k = s["type"]
    good = {"object": lambda: isinstance(v, dict), "array": lambda: isinstance(v, list), "string": lambda: isinstance(v, str), "boolean": lambda: isinstance(v, bool),
            "integer": lambda: not isinstance(v, bool) and (isinstance(v, int) or isinstance(v, float) and v.is_integer()),
            "number": lambda: not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)}[k]()
    if not good:
        return f"{at} must be {'an' if k[0] in 'aio' else 'a'} {k}"
    if "enum" in s and v not in s["enum"]:
        return f"{at} must be one of {', '.join(s['enum'])}"
    if k in ("number", "integer") and not s.get("minimum", -math.inf) <= v <= s.get("maximum", math.inf):
        return f"{at} must be from {s['minimum']:g} to {s['maximum']:g}"
    if k == "string" and len(v) > s.get("maxLength", math.inf):
        return f"{at} is too long"
    if k == "array":
        if not s.get("minItems", 0) <= len(v) <= s.get("maxItems", math.inf):
            return f"{at} has {len(v)} items; it takes {s.get('minItems', 0)} to {s.get('maxItems', 'any number')}"
        return next((e for i, x in enumerate(v) if (e := wrong(x, s["items"], f"{at}[{i}]"))), None)
    if k == "object":
        if miss := [n for n in s["required"] if n not in v]:
            return f"{at} needs {', '.join(miss)}"
        if more := [n for n in v if n not in s["properties"]]:
            return f"{at} has unknown {', '.join(more)}"
        return next((e for n, x in v.items() if (e := wrong(x, s["properties"][n], n if at == "arguments" else f"{at}.{n}"))), None)
    return None


class Window:
    """Passes requests to the one window that allows assistants, and its answers back."""

    def __init__(self, patience=120, hold=20):
        self.patience, self.hold = patience, hold
        self.on = threading.Condition()
        self.id, self.poll, self.seen, self.busy, self.last = None, 0, 0.0, False, 0
        self.queue, self.answers = deque(), {}

    def listen(self, q, alive=lambda: True):
        """The window asks for work, handing in the last answer. The window used last is the one that's used."""
        me = str(q["window"])
        with self.on:
            done = q.get("done")
            if done and done["id"] in self.answers:
                self.answers[done["id"]] = done
                self.on.notify_all()
            if q.get("leave"):
                if self.id == me:
                    self.id = None
                    self.on.notify_all()
                return dict(gone=True)
            if q.get("take"):
                self.id = me
                self.on.notify_all()
            if self.id != me:
                return dict(gone=True)
            self.poll += 1
            mine, end, self.busy = self.poll, time.monotonic() + self.hold, False
            while True:
                if self.id != me:
                    return dict(gone=True)
                if self.poll != mine or not alive() or time.monotonic() > end:
                    return {}
                self.seen = time.monotonic()
                if self.queue:
                    self.busy = True
                    return dict(call=self.queue.popleft())
                self.on.wait(0.5)

    def ask(self, name, args):
        with self.on:
            if self.id is None:
                raise LookupError("No SheetCut window is open. Ask the user to open SheetCut in a browser.")
            if not self.busy and time.monotonic() - self.seen > 5:
                raise LookupError("The SheetCut window is closed or asleep. Ask the user to open it.")
            self.last += 1
            n, call, end, who = self.last, dict(id=self.last, tool=name, args=args), time.monotonic() + self.patience, self.id
            self.answers[n] = None
            self.queue.append(call)
            self.on.notify_all()
            try:
                while not self.answers[n]:
                    waiting = call in self.queue
                    if waiting and self.id != who:
                        raise LookupError("The user went to another SheetCut window. Nothing was done.")
                    if time.monotonic() > end:
                        raise LookupError("SheetCut didn't answer. " + ("Nothing was done." if waiting else "The change may still have been made: look with get_shapes before trying again."))
                    self.on.wait(0.5)
                return self.answers[n]
            finally:
                del self.answers[n]
                if call in self.queue:
                    self.queue.remove(call)


def error(n, code, text):
    return dict(jsonrpc="2.0", id=n, error=dict(code=code, message=text))


def result(text, bad=False):
    return dict(content=[dict(type="text", text=text)], isError=bad)


def run(window, name, args):
    if e := wrong(args, BY_NAME[name]["inputSchema"]):
        return result(e, True)
    try:
        a = window.ask(name, args)
    except LookupError as e:
        return result(str(e), True)
    if a.get("error"):
        return result(str(a["error"]), True)
    r = result(json.dumps(a.get("result"), separators=(",", ":"), ensure_ascii=False))
    if a.get("jpeg"):
        r["content"].append(dict(type="image", data=a["jpeg"], mimeType="image/jpeg"))
    return r


def reply(window, body, version=None):
    """One MCP message in, (HTTP status, answer or None) out. There are no sessions."""
    try:
        q = json.loads(body)
    except ValueError:
        return 400, error(None, -32700, "that isn't JSON")
    if not isinstance(q, dict) or q.get("jsonrpc") != "2.0":
        return 400, error(None, -32600, "send one JSON-RPC 2.0 message at a time")
    if "id" not in q or "method" not in q:
        return 202, None                        # a notification, or an answer to something never asked
    n, does, p = q["id"], q["method"], q.get("params") or {}
    if version and version not in VERSIONS and does != "initialize":
        return 400, error(n, -32600, f"unsupported protocol version; use {', '.join(VERSIONS)}")
    if not isinstance(p, dict):
        return 200, error(n, -32602, "params must be an object")
    if does == "initialize":
        v = p.get("protocolVersion")
        r = dict(protocolVersion=v if v in VERSIONS else VERSIONS[0], capabilities=dict(tools={}), serverInfo=dict(name="sheetcut", title="SheetCut", version="1.0"), instructions=ABOUT)
    elif does == "ping":
        r = {}
    elif does == "tools/list":
        r = dict(tools=TOOLS)
    elif does == "tools/call":
        if not isinstance(p.get("name"), str) or p["name"] not in BY_NAME:
            return 200, error(n, -32602, "no such tool")
        a = p.get("arguments")
        r = run(window, p["name"], {} if a is None else a)
    else:
        return 200, error(n, -32601, "no such method")
    return 200, dict(jsonrpc="2.0", id=n, result=r)
