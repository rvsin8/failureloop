"""Lazy local-only TorchVision adapter. Never downloads weights during a job."""
import hashlib
import os
from pathlib import Path
from .engine import ContractError

WEIGHT_NAME="fasterrcnn_resnet50_fpn_v2_coco-dd69338a.pth"
_model=None
_metadata=None

def weights_path():
    return Path(os.environ.get("FAILURELOOP_WEIGHTS",str(Path.home()/".cache/torch/hub/checkpoints"/WEIGHT_NAME)))

def detector_metadata():
    try:import torch,torchvision
    except ImportError as e:raise ContractError("DETECTOR_DEPENDENCY","Install requirements-inference.txt, then run python scripts/acquire_model.py. Imported predictions work without PyTorch.") from e
    path=weights_path()
    if not path.is_file():raise ContractError("WEIGHTS_MISSING","Install the recorded COCO_V1 weights using python scripts/acquire_model.py; jobs never download weights.",str(path))
    checksum=hashlib.file_digest(path.open("rb"),"sha256").hexdigest()
    if not checksum.startswith("dd69338a"):raise ContractError("WEIGHTS_CHECKSUM","Weight checksum does not match the supported COCO_V1 artifact.")
    return {"weights_hash":checksum,"torch_version":torch.__version__,"torchvision_version":torchvision.__version__,"preprocessing":{"adapter":"fasterrcnn_resnet50_fpn_v2","weights":"COCO_V1","input":"RGB float [0,1] CHW","min_size":800,"max_size":1333,"box_format":"continuous xywh","device":os.environ.get("FAILURELOOP_DEVICE","cpu"),"seed":0}}

def predict(path,configuration,classes):
    global _model,_metadata
    import torch
    from torchvision.models.detection import fasterrcnn_resnet50_fpn_v2,FasterRCNN_ResNet50_FPN_V2_Weights
    from PIL import Image
    meta=detector_metadata()
    if configuration["weights_hash"]!=meta["weights_hash"]:raise ContractError("WEIGHTS_CHECKSUM","Installed weights differ from the recorded configuration.")
    device=meta["preprocessing"]["device"]
    if _model is None:
        torch.manual_seed(0);torch.set_num_threads(min(4,os.cpu_count() or 1))
        torch.use_deterministic_algorithms(True)
        _model=fasterrcnn_resnet50_fpn_v2(weights=None,weights_backbone=None)
        _model.load_state_dict(torch.load(weights_path(),map_location="cpu",weights_only=True))
        _model.eval().to(device);_metadata=meta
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
