"""Step 3: puts her textures into the fitted .glb (colour and normal image per material).
   python 3_textures.py <fitted.glb> <folder of the exported model files> <out.glb>
A folder with a textures.json (material: image; pippa_1_export.py writes one) is used as that says, without normal maps."""
import io, json, os, struct, sys
from PIL import Image

src, folder, out = sys.argv[1:4]
A = "FortniteGame/Plugins/GameFeatures/"
BODY = A + "BRCosmetics/Content/Characters/Player/Female/Medium/Bodies/F_MED_DryerPawn/Textures/T_DryerPawn_"
SHOE = A + "CosmeticShoes/Content/Assets/FORT_Shoes/Shoe_DryerPawn/Textures/T_DryerPawn_Shoe_"
FILES = {"MI_DryerPawn_Body": (BODY + "Body_CL.png", BODY + "Body_N.png"), "MI_DryerPawn_FaceAcc": (BODY + "FaceAcc_CL.png", BODY + "FaceAcc_N.png"),
         "MI_DryerPawn_Head": (BODY + "Head_CL.png", BODY + "Head_N.png"), "MI_DryerPawn_Shoe": (SHOE + "ColorL.png", SHOE + "N.png")}
TABLE = os.path.join(folder, "textures.json")
if os.path.isfile(TABLE):
    with open(TABLE) as f:
        FILES = {k: (v, None) for k, v in json.load(f).items()}

data = open(src, "rb").read()
n = struct.unpack_from("<I", data, 12)[0]
doc, blob = json.loads(data[20:20 + n]), bytearray(data[28 + n:])


def add(path, normal):
    im = Image.open(os.path.join(folder, path)).convert("RGB")  # the alpha channel is a mask of Unreal's, not see-through
    if normal:  # Unreal's normal maps have green down, glTF's up
        r, g, b = im.split()
        im = Image.merge("RGB", (r, g.point(lambda v: 255 - v), b))
    f = io.BytesIO()
    im.save(f, "PNG")
    blob.extend(bytes(-len(blob) % 4))
    doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": f.tell()})
    blob.extend(f.getvalue())
    doc.setdefault("images", []).append({"bufferView": len(doc["bufferViews"]) - 1, "mimeType": "image/png", "name": os.path.basename(path)})
    doc.setdefault("textures", []).append({"source": len(doc["images"]) - 1})
    return {"index": len(doc["textures"]) - 1}


for m in doc["materials"]:
    colour, normal = FILES[m["name"]]
    m["pbrMetallicRoughness"] = {"baseColorTexture": add(colour, False), "metallicFactor": 0, "roughnessFactor": 0.8}
    if normal:
        m["normalTexture"] = add(normal, True)
    for k in ("emissiveFactor", "extensions", "alphaMode"):
        m.pop(k, None)
blob.extend(bytes(-len(blob) % 4))
doc["buffers"][0]["byteLength"] = len(blob)
head = json.dumps(doc, separators=(",", ":")).encode()
head += b" " * (-len(head) % 4)
with open(out, "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(blob)) + struct.pack("<I4s", len(head), b"JSON") + head + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
print("WROTE", out, len(doc["materials"]), "materials,", len(doc["images"]), "images,", os.path.getsize(out) // 1024, "KB")
