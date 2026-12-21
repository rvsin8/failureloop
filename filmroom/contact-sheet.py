"""Render an annotated contact sheet from the retained original fixture, not the UI."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent / "examples" / "fixture-evidence"
MANIFEST = json.loads((ROOT / "manifest.json").read_bytes())["file_hashes"]


def retained(path):
    data = (ROOT / path).read_bytes()
    if hashlib.sha256(data).hexdigest() != MANIFEST[path]:
        raise ValueError(f"Manifest mismatch for {path}")
    return data


def font(size, bold=False):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default(size)


def line_box(draw, box, color, step=0):
    x, y, right, bottom = box
    if not step:
        draw.rectangle(box, outline=color, width=3)
        return
    for a in range(x, right, step):
        for b in (y, bottom):
            draw.line((a, b, min(a + step // 2, right), b), fill=color, width=3)
    for a in range(y, bottom, step):
        for b in (x, right):
            draw.line((b, a, b, min(a + step // 2, bottom)), fill=color, width=3)


def main(output):
    image = next(row for row in json.loads(retained("annotations.json"))["images"] if row["transform"] == "identity")
    digest = image["hash"]
    frame = Image.open(BytesIO(retained(f"images/{digest}.png"))).convert("RGB")
    metrics = json.loads(retained("metrics.json"))
    paper, ink, dim = "#f6f0df", "#181812", "#4b493c"
    orange, green, blue, red = "#b9410c", "#347111", "#64b4ff", "#ff854d"
    art = Image.new("RGB", (1170, 595), paper)
    draw = ImageDraw.Draw(art)
    draw.rectangle((30, 27, 109, 34), fill=orange)
    draw.text((30, 45), "THE ORIGINAL FRAME", fill=ink, font=font(48, True))
    draw.text((31, 109), "A stored synthetic fixture: the cup stays visible, but the baseline names it wrong.", fill=dim, font=font(20))
    for x, side in ((30, "a"), (600, "b")):
        width, height, top = 540, 337, 172
        draw.text((x, 145), "A / BASELINE FIXTURE" if side == "a" else "B / COMPARATOR FIXTURE", fill=ink, font=font(16, True))
        art.paste(frame.resize((width, height), Image.Resampling.LANCZOS), (x, top))
        row = next(m for m in metrics[side]["per_image"] if m["image_id"] == image["id"])
        extras=set(row["false_positives"])
        misses=set(row["false_negatives"])
        matches={m["prediction_id"] for m in row["matches"]}
        preds=json.loads(retained(f"predictions_{side}.json"))["predictions"][digest]
        boxes=[(a["bbox"],blue,8) for a in image["annotations"] if a["id"] in misses]
        boxes.extend((p["bbox"],"#bcec88",0) for p in preds if p["id"] in matches)
        boxes.extend((p["bbox"],red,14) for p in preds if p["id"] in extras)
        for (left, up, bw, bh), color, dash in boxes:
            sx, sy = width / image["width"], height / image["height"]
            # Offset the dashed mark slightly to retain underlying matched/missed marks.
            p = 4 if dash == 14 else 0
            coords=(round(x+left*sx)+p, round(top+up*sy)+p, round(x+(left+bw)*sx)-p, round(top+(up+bh)*sy)-p)
            line_box(draw,coords,color,dash)
        for j, (label, key, color) in enumerate((("matched","tp",green),("extra","fp",orange),("missed","fn","#285c9b"))):
            mark_x=x+177*j
            draw.text((mark_x,520),str(row[key]),fill=color,font=font(29,True))
            draw.text((mark_x+25,530),label,fill=ink,font=font(17))
    draw.line((30,561,1140,561),fill="#a7a18b",width=1)
    draw.text((30,570),"SAVED SYNTHETIC EVIDENCE • ANNOTATED CONTACT SHEET",fill=dim,font=font(12,True))
    draw.text((950,570),f"PNG {digest[:12]}…",fill=dim,font=font(12))
    art.save(output, format="JPEG", quality=84, optimize=True, progressive=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.output)
