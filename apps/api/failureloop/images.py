from __future__ import annotations
import io
import json
import warnings
import zipfile
from pathlib import PurePosixPath
from PIL import Image, ImageEnhance, ImageFilter, ImageDraw, __version__ as PILLOW_VERSION
from .engine import ContractError, bytes_hash, digest, validate_detections

MAX_COMPRESSED=200*1024*1024
MAX_EXPANDED=500*1024*1024
MAX_JSON=10*1024*1024
MAX_PIXELS=12_000_000
PRESETS=[("brightness_065",{"factor":0.65}),("brightness_135",{"factor":1.35}),("blur_1",{"radius":1}),("blur_2",{"radius":2}),("jpeg_35",{"quality":35}),("jpeg_70",{"quality":70})]

def normalized_image(raw):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as im:
                if im.format not in {"JPEG","PNG","WEBP"}:
                    raise ContractError("UNSUPPORTED_IMAGE","Only PNG, JPEG, and WebP images are supported.")
                if im.width*im.height>MAX_PIXELS:raise ContractError("SIZE_LIMIT","Images are limited to 12 megapixels.")
                if im.getexif().get(274,1)!=1:raise ContractError("ROTATED_EXIF","Normalize EXIF orientation before labeling; rotated images are rejected.")
                if getattr(im,"n_frames",1)!=1:raise ContractError("ANIMATED_IMAGE","Animated images are unsupported.")
                out=im.convert("RGB").copy()
        buf=io.BytesIO();out.save(buf,"PNG")
        return out,buf.getvalue()
    except ContractError:raise
    except Exception as e:raise ContractError("INVALID_IMAGE","Cannot decode image safely.",str(e)) from e

def transform(raw,name,parameters):
    im,_=normalized_image(raw)
    if name.startswith("brightness_"):im=ImageEnhance.Brightness(im).enhance(parameters["factor"])
    elif name.startswith("blur_"):im=im.filter(ImageFilter.GaussianBlur(parameters["radius"]))
    elif name.startswith("jpeg_"):
        buf=io.BytesIO();im.save(buf,"JPEG",quality=parameters["quality"],subsampling=2,optimize=False)
        im=Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    elif name!="identity":raise ContractError("UNKNOWN_TRANSFORM","Unsupported transform.")
    out=io.BytesIO();im.save(out,"PNG")
    return out.getvalue()

def retain_image(store,raw,metadata):
    im,normalized=normalized_image(raw)
    h=bytes_hash(normalized)
    (store.root/"images"/(h+".png")).write_bytes(normalized)
    return {**metadata,"hash":h,"source_hash":bytes_hash(raw),"pixel_hash":bytes_hash(im.tobytes()),"width":im.width,"height":im.height,"url":"/api/v1/images/"+h+".png"}

def safe_archive(raw):
    if len(raw)>MAX_COMPRESSED:raise ContractError("SIZE_LIMIT","Archive exceeds 200 MB compressed.")
    try:z=zipfile.ZipFile(io.BytesIO(raw))
    except Exception as e:raise ContractError("INVALID_ARCHIVE","Expected an unencrypted ZIP archive.") from e
    if sum(i.file_size for i in z.infolist())>MAX_EXPANDED:raise ContractError("SIZE_LIMIT","Archive exceeds 500 MB expanded.")
    if len(z.infolist())>300:raise ContractError("SIZE_LIMIT","Archive contains too many entries.")
    files={}
    for entry in z.infolist():
        name=entry.filename
        path=PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name or "\x00" in name or (entry.external_attr>>16)&0o170000==0o120000:
            raise ContractError("UNSAFE_ARCHIVE","Absolute paths, traversal, links, and platform paths are rejected.",name)
        if entry.flag_bits&1:raise ContractError("UNSAFE_ARCHIVE","Encrypted entries are unsupported.")
        if entry.is_dir():continue
        if path.suffix.lower() not in {".png",".jpg",".jpeg",".webp"}:raise ContractError("UNSUPPORTED_FILE","Archive must contain image files only; supply COCO JSON separately.",name)
        if name in files:raise ContractError("DUPLICATE_PATH","Duplicate archive path.",name)
        if entry.file_size>MAX_EXPANDED:raise ContractError("SIZE_LIMIT","Entry exceeds size limit.")
        files[name]=z.read(entry)
    if not 1<=len(files)<=100:raise ContractError("IMAGE_LIMIT","Provide between 1 and 100 images.")
    return files

def import_dataset(store,archive,annotations,classes,complete,name="Imported dataset"):
    if not complete:raise ContractError("INCOMPLETE_LABELS","Affirm exhaustive labeling of every declared class before importing.")
    if not isinstance(classes,list) or not classes or len(set(classes))!=len(classes) or not all(isinstance(c,str) and c.strip() for c in classes):raise ContractError("CLASS_SCOPE","Declare unique nonempty category names.")
    if len(annotations)>MAX_JSON:raise ContractError("SIZE_LIMIT","Annotation JSON exceeds 10 MB.")
    try:coco=json.loads(annotations,parse_constant=lambda x:(_ for _ in ()).throw(ValueError(x)))
    except Exception as e:raise ContractError("INVALID_JSON","Malformed annotation JSON.") from e
    if not isinstance(coco,dict) or not all(isinstance(coco.get(k),list) for k in ("images","annotations","categories")):raise ContractError("INVALID_COCO","COCO JSON requires images, annotations, and categories arrays.")
    def valid_id(value):return isinstance(value,(str,int)) and not isinstance(value,bool) and value!=""
    for group in ("images","annotations","categories"):
        for record in coco[group]:
            if not isinstance(record,dict) or not valid_id(record.get("id")):raise ContractError("INVALID_COCO","Each COCO record requires a string or integer identifier.",group)
    for category in coco["categories"]:
        if not isinstance(category.get("name"),str) or not category["name"].strip():raise ContractError("INVALID_COCO","Every category requires a nonempty name.")
    for image in coco["images"]:
        if not isinstance(image.get("file_name"),str) or not all(type(image.get(k)) is int and image[k]>0 for k in ("width","height")):raise ContractError("INVALID_COCO","Images require a filename and positive integer dimensions.")
    for annotation in coco["annotations"]:
        if not valid_id(annotation.get("image_id")) or not valid_id(annotation.get("category_id")):raise ContractError("INVALID_COCO","Annotations require image and category references.")
    files=safe_archive(archive)
    cats={}
    for c in coco["categories"]:
        if c.get("id") in cats or c.get("name") in cats.values():raise ContractError("DUPLICATE_ID","Category identifiers and names must resolve uniquely.")
        cats[c.get("id")]=c.get("name")
    if not set(classes)<=set(cats.values()):raise ContractError("UNKNOWN_CLASS","Class scope contains a category absent from COCO metadata.")
    image_ids=set();names=set();images=[];ann_ids=set();all_annotations={}
    for a in coco["annotations"]:
        if a.get("id") in ann_ids:raise ContractError("DUPLICATE_ID","Annotation IDs must be unique.")
        ann_ids.add(a.get("id"))
        if a.get("iscrowd",0) or a.get("ignore",0):raise ContractError("UNSUPPORTED_ANNOTATION","Crowd and ignored annotations are unsupported.")
        if a.get("category_id") not in cats:raise ContractError("UNKNOWN_CLASS","Annotation references an unknown category.")
        all_annotations.setdefault(a.get("image_id"),[]).append(a)
    staged=[]
    for im in coco["images"]:
        key=im.get("id");fn=im.get("file_name")
        if key in image_ids or fn in names:raise ContractError("DUPLICATE_ID","Image IDs and filenames must be unique.")
        image_ids.add(key);names.add(fn)
        if fn not in files:raise ContractError("MISSING_IMAGE","Annotation image is absent from archive.",fn)
        decoded,normalized=normalized_image(files[fn])
        if [im.get("width"),im.get("height")]!=[decoded.width,decoded.height]:raise ContractError("DIMENSION_MISMATCH","COCO dimensions disagree with decoded image.",fn)
        rows=[{"id":str(a["id"]),"category_name":cats[a["category_id"]],"bbox":a.get("bbox")} for a in all_annotations.get(key,[]) if cats[a["category_id"]] in classes]
        validate_detections(rows,{"width":decoded.width,"height":decoded.height},classes)
        staged.append((im,rows,files[fn]))
    if set(files)!=names or not set(all_annotations)<=image_ids:raise ContractError("UNRESOLVED_REFERENCE","Every archive image and annotation reference must resolve exactly.")
    # Commit metadata only after the complete dataset validates.
    for im,rows,normalized in staged:
        image_id="image_"+str(im["id"])
        images.append(retain_image(store,normalized,{"id":image_id,"root_id":image_id,"name":im["file_name"],"annotations":rows,"transform":"identity","parameters":{},"review":"approved","split":"discovery"}))
    body={"name":name,"origin":"user_import","classes":classes,"annotation_complete":True,"images":images,"split":"discovery","annotation_hash":digest([i["annotations"] for i in images])}
    body["content_hash"]=digest(body)
    return store.put("dataset",body)

def fixture_dataset(store):
    im=Image.new("RGB",(960,600),(23,30,37));d=ImageDraw.Draw(im)
    for y in range(600):
        c=int(26+y*.035);d.line((0,y,960,y),fill=(c,c+5,c+9))
    d.rectangle((0,420,960,600),fill=(70,73,70));d.line((0,420,960,420),fill=(118,123,114),width=3)
    for x in range(0,960,48):d.line((x,0,x,420),fill=(40,47,52))
    d.ellipse((195,464,455,508),fill=(30,36,35));d.ellipse((560,465,805,503),fill=(33,38,37))
    d.rounded_rectangle((274,130,360,185),radius=12,fill=(178,194,189));d.rectangle((284,110,350,135),fill=(218,225,215))
    d.rounded_rectangle((242,175,395,480),radius=32,fill=(91,141,121));d.rounded_rectangle((259,198,285,438),radius=12,fill=(131,175,152));d.rectangle((244,290,394,365),fill=(220,211,176));d.text((270,318),"FIELD / 01",fill=(50,62,52))
    d.ellipse((704,303,808,420),outline=(173,164,143),width=19);d.rounded_rectangle((570,284,730,480),radius=15,fill=(187,177,150));d.ellipse((570,276,730,308),fill=(216,205,175));d.ellipse((583,283,717,300),fill=(79,73,58))
    d.text((38,36),"FAILURELOOP  /  SYNTHETIC CONTRACT FIXTURE",fill=(164,176,175));d.text((38,555),"BENCH_014  |  960 x 600  |  EXHAUSTIVE LABELS: BOTTLE, CUP",fill=(177,184,173))
    out=io.BytesIO();im.save(out,"PNG")
    annotations=[{"id":"gt-bottle","category_name":"bottle","bbox":[242,110,153,370]},{"id":"gt-cup","category_name":"cup","bbox":[570,276,238,204]}]
    image=retain_image(store,out.getvalue(),{"id":"bench-014","root_id":"bench-014","name":"bench_014.png","annotations":annotations,"transform":"identity","parameters":{},"review":"approved","split":"locked"})
    body={"name":"Workbench · contract fixture","origin":"synthetic_fixture","classes":["bottle","cup"],"annotation_complete":True,"images":[image],"split":"locked","annotation_hash":digest(annotations),"provenance":"Programmatically drawn by FAILURELOOP. Synthetic contract fixture; not measured detector performance."}
    body["content_hash"]=digest(body)
    return store.put("dataset",body)
