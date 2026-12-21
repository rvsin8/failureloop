"""Run actual COCO_V1 inference and retain the observed detections, not accuracy claims."""
import argparse
import json
import platform
import time
from pathlib import Path
from PIL import Image,ImageDraw
from failureloop.detector import detector_metadata,predict
from failureloop.engine import bytes_hash

p=argparse.ArgumentParser();p.add_argument('image');p.add_argument('--output',default='verification/real-inference.json');args=p.parse_args()
path=Path(args.image);meta=detector_metadata();started=time.perf_counter();predictions=predict(path,meta,['person']);elapsed=time.perf_counter()-started
out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
report={'schema_version':1,'source':'Grace Hopper portrait, James S. Davis / U.S. Navy, 1984; Matplotlib sample_data/grace_hopper.jpg','source_hash':bytes_hash(path.read_bytes()),'configuration':meta,'hardware':platform.platform(),'elapsed_seconds':elapsed,'predictions':predictions,'note':'Actual CPU inference including model initialization. No measured accuracy claim; no independently reviewed exhaustive labels in this smoke test.'}
out.write_text(json.dumps(report,indent=2))
im=Image.open(path).convert('RGB');d=ImageDraw.Draw(im)
for row in predictions:
 if row['score']>=.5:
  x,y,w,h=row['bbox'];d.rectangle((x,y,x+w,y+h),outline=(185,225,157),width=3);d.rectangle((x,y,x+140,y+24),fill=(185,225,157));d.text((x+5,y+6),f"{row['category_name']} {row['score']:.4f}",fill=(12,30,13))
im.save(out.with_suffix('.png'));print(json.dumps({'elapsed_seconds':elapsed,'detections_above_0_5':len([r for r in predictions if r['score']>=.5]),'report':str(out)}))
