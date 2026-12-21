"""Explicit user-run weight acquisition; torch validates the filename checksum."""
from torchvision.models.detection import FasterRCNN_ResNet50_FPN_V2_Weights
weights=FasterRCNN_ResNet50_FPN_V2_Weights.COCO_V1
weights.get_state_dict(progress=True,check_hash=True)
print("COCO_V1 acquired. Configure FAILURELOOP_WEIGHTS if using a custom location.")
