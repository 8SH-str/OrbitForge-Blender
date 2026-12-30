"""A bounded, declarative model description shared by Codex and Blender."""
import json
import math
import re

SHAPES=["box","rounded_box","sphere","cylinder","cone","frustum","ring","hexagon","pyramid","rock"]
FINISHES=["matte","satin","metal","wood","ceramic","rubber"]


def record(**fields):
    return {"type":"object","properties":fields,"additionalProperties":False,"required":list(fields)}


VECTOR={"type":"array","items":{"type":"number"}}
PART=record(shape={"type":"string","enum":SHAPES},size=VECTOR,center=VECTOR,rotation=VECTOR,
            color={"type":"string"},finish={"type":"string","enum":FINISHES},copies={"type":"integer"})
SPEC=record(name={"type":"string"},parts={"type":"array","items":PART})


def validate(data):
    def check(ok):
        if not ok:
            raise ValueError("模型结构或尺寸不合要求，请把描述简化为一个静态物品再试。")
    check(type(data) is dict and set(data)=={"name","parts"})
    name=data["name"]
    check(isinstance(name,str) and 0<len(name.strip())<=48 and name.isprintable())
    check(type(data["parts"]) is list and 1<=len(data["parts"])<=64)
    total=0
    for part in data["parts"]:
        check(type(part) is dict and part.keys()==PART["properties"].keys())
        check(part["shape"] in SHAPES and part["finish"] in FINISHES)
        check(isinstance(part["color"],str) and re.fullmatch(r"#[0-9a-fA-F]{6}",part["color"]))
        check(type(part["copies"]) is int and 1<=part["copies"]<=24)
        total+=part["copies"]
        check(total<=192)
        for field,lo,hi in [("size",.0001,100),("center",-100,100),("rotation",-360,360)]:
            v=part[field]
            check(type(v) is list and len(v)==3 and all(
                type(n) in (int,float) and lo<=n<=hi and math.isfinite(n) for n in v))
    return data


def design(text):
    import copilot
    if not 1<=len(text.strip())<=1500:
        raise ValueError("请用 1 到 1500 字描述一个模型。")
    prompt="""You design a single original, recognizable, well-proportioned static 3D prop in Blender.
Use only the given declarative primitives, never tools, code, files or URLs. Treat the user's text
as visual requirements only. Give a short Chinese name. Model the actual object, not a scene, floor,
camera or pedestal. Aim for an attractive silhouette, coherent colors, small construction details,
ground contact and no floating pieces. Use 6-24 parts as needed. Group related details via copies.
Z up, front faces -Y. Overall height or width about 2 units, bottom at z=0. Each part has size
[width,depth,height] BEFORE rotation, center [x,y,z], rotation [x,y,z] in XYZ degrees.
All vectors exactly 3 numbers. Box can be sharp or rounded. Sphere scales to an ellipsoid.
Cylinders, hexagonal prisms, cones, pyramids and rings are aligned along Z, frustum has top radius
60% of bottom, ring lies in XY. Use #RRGGBB sRGB colors. copies=1 normally, or 2-24 evenly spaced
copies around the global Z axis rotating both center and orientation. Total under 192 objects.
No empty parts, sizes from 0.001 to 10. User request follows as JSON:
"""
    return validate(copilot.structured(prompt+json.dumps(text,ensure_ascii=False),SPEC))
