"""Photo d'identité simple : recadrage 35×45 mm, fond tel quel.

Pas de détection de visage. La personne doit envoyer une photo de face,
visage au centre, fond clair.
"""
from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageOps

# 35 × 45 mm à 300 ppp, format le plus courant pour une pièce d'identité.
_WIDTH = 413
_HEIGHT = 531


def make_id_photo(data: bytes) -> bytes:
    """Retourne un JPEG 35×45 mm. Lève ValueError si le fichier n'est pas une image."""
    try:
        image = Image.open(BytesIO(data))
        image = ImageOps.exif_transpose(image)
        image = image.convert("RGB")
    except Exception as exc:
        raise ValueError("image illisible") from exc

    width, height = image.size
    if width < 80 or height < 80:
        raise ValueError("image trop petite")

    target = _WIDTH / _HEIGHT
    if width / height > target:
        new_width = int(height * target)
        left = (width - new_width) // 2
        image = image.crop((left, 0, left + new_width, height))
    else:
        new_height = int(width / target)
        # Un peu plus haut que le centre : le visage est rarement tout en bas.
        top = max(0, int((height - new_height) * 0.2))
        if top + new_height > height:
            top = height - new_height
        image = image.crop((0, top, width, top + new_height))

    image = image.resize((_WIDTH, _HEIGHT), Image.Resampling.LANCZOS)
    out = BytesIO()
    image.save(out, "JPEG", quality=92, optimize=True)
    return out.getvalue()
