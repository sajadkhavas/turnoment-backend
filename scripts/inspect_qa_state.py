"""Read-only support snapshot; deliberately excludes user identity and image bytes."""
import json

from apps.gaming_centers.models import GamingCenter
from apps.gaming_resources.models import PhotoSubmission
from apps.gaming_resources.photos import center_cover

center = GamingCenter.objects.filter(public_id="sajad-qa-gaming-center").first()
report = {"qaCenterFound": center is not None, "coverImage": None, "recentPhotos": []}
if center is not None:
    report["coverImage"] = center_cover(center)
    report["recentPhotos"] = [
        {"id": str(item.pk), "purpose": item.purpose, "state": item.state}
        for item in PhotoSubmission.objects.filter(center=center).order_by("-created_at")[:10]
    ]
print(json.dumps(report, ensure_ascii=False))
