"""Lazy local-only TorchVision adapter. Never downloads weights during a job."""
import hashlib
import os
from pathlib import Path
from .engine import ContractError

WEIGHT_NAME="fasterrcnn_resnet50_fpn_v2_coco-dd69338a.pth"
WEIGHT_SHA256="dd69338a24b8d7381807e247652bdc356325bcbaf1cd3e092e00e0a1a58706bf"
_model=None
_metadata=None

def weights_path():
    return Path(os.environ.get("FAILURELOOP_WEIGHTS",str(Path.home()/".cache/torch/hub/checkpoints"/WEIGHT_NAME)))

def verify_weights(path):
    if not path.is_file():raise ContractError("WEIGHTS_MISSING","Install the recorded COCO_V1 weights using python scripts/acquire_model.py; jobs never download weights.",str(path))
    with path.open("rb") as handle:checksum=hashlib.file_digest(handle,"sha256").hexdigest()
    if checksum!=WEIGHT_SHA256:raise ContractError("WEIGHTS_CHECKSUM","Weight checksum does not match the complete SHA-256 of the supported COCO_V1 artifact.")
    return checksum

def require_runtime(configuration, metadata):
    if configuration.get("weights_hash")!=metadata["weights_hash"]:
        raise ContractError("WEIGHTS_CHECKSUM","Installed weights differ from the recorded configuration.")
    if any(configuration.get(key)!=metadata[key] for key in ("torch_version","torchvision_version","preprocessing")):
        raise ContractError("DETECTOR_RUNTIME_MISMATCH","Installed detector runtime or preprocessing differs from the recorded configuration. Create a new configuration for this runtime.")

def detector_metadata():
    try:import torch,torchvision
    except ImportError as e:raise ContractError("DETECTOR_DEPENDENCY","Install requirements-inference.txt, then run python scripts/acquire_model.py. Imported predictions work without PyTorch.") from e
    path=weights_path()
    checksum=verify_weights(path)
    return {"weights_hash":checksum,"torch_version":torch.__version__,"torchvision_version":torchvision.__version__,"preprocessing":{"adapter":"fasterrcnn_resnet50_fpn_v2","weights":"COCO_V1","input":"RGB float [0,1] CHW","min_size":800,"max_size":1333,"box_format":"continuous xywh","device":os.environ.get("FAILURELOOP_DEVICE","cpu"),"seed":0}}

def predict(path,configuration,classes):
    global _model,_metadata
    import torch
    from torchvision.models.detection import fasterrcnn_resnet50_fpn_v2,FasterRCNN_ResNet50_FPN_V2_Weights
    from PIL import Image
    meta=detector_metadata()
    require_runtime(configuration,meta)
    device=meta["preprocessing"]["device"]
    if _model is None or _metadata!=meta:
        torch.manual_seed(0);torch.set_num_threads(min(4,os.cpu_count() or 1))
        torch.use_deterministic_algorithms(True)
        model=fasterrcnn_resnet50_fpn_v2(weights=None,weights_backbone=None)
        model.load_state_dict(torch.load(weights_path(),map_location="cpu",weights_only=True))
        model.eval().to(device);_model=model;_metadata=meta
    weights=FasterRCNN_ResNet50_FPN_V2_Weights.COCO_V1
    with Image.open(path) as image:
        width,height=image.size
        tensor=weights.transforms()(image.convert("RGB")).to(device)
    with torch.inference_mode():output=_model([tensor])[0]
    rows=[]
    for index,(box,label,score) in enumerate(zip(output["boxes"].cpu().tolist(),output["labels"].cpu().tolist(),output["scores"].cpu().tolist())):
        name=weights.meta["categories"][label]
        if name not in classes:continue
        x1,y1,x2,y2=box
        # TorchVision already clips detections to image bounds. Reject, never alter geometry.
        if x2>x1 and y2>y1:rows.append({"id":f"prediction-{index:05d}","category_name":name,"bbox":[x1,y1,x2-x1,y2-y1],"score":score})
    return rows
