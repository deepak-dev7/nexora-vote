import io

from PIL import Image, ImageOps, UnidentifiedImageError

from app.security import Rejected


def uploaded_image(upload):
    if not upload or not upload.filename:
        return None
    try:
        contents = upload.read(2_000_001)
        if len(contents) > 2_000_000:
            raise Rejected("Choose an image smaller than 2 MB.")
        with Image.open(io.BytesIO(contents)) as source:
            if source.format not in {"JPEG", "PNG", "WEBP"} or source.width * source.height > 12_000_000:
                raise Rejected("Choose a JPEG, PNG or WebP image under 12 megapixels.")
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((640, 640))
            output = io.BytesIO()
            image.save(output, "JPEG", quality=87)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise Rejected("The uploaded image is unreadable.") from error
