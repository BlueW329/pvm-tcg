"""Private original files and on-demand review previews. No public media mount."""
from contextlib import contextmanager
from hashlib import file_digest
from pathlib import Path
from threading import BoundedSemaphore
from uuid import uuid4
import shutil
import warnings

from fastapi import HTTPException, Request
from PIL import Image, ImageOps
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

try:
    from pillow_heif import register_heif_opener
except ImportError:
    pass  # Some local development environments have only Pillow.
else:
    register_heif_opener()

MAX_FILE = 50 * 1024**2
MAX_BODY = 3 * MAX_FILE + 65536
MAX_PIXELS = 100_000_000
decoders = BoundedSemaphore(1)
formats = ("JPEG","PNG","WEBP","HEIF")
uploads = BoundedSemaphore(3)


def directory(store):
    path = Path(str(store.path)+".evidence").resolve()
    root = Path(__file__).resolve().parents[1]
    if any(path.is_relative_to(root/name) for name in ("participant","renderer","studio","website","assets")):
        raise RuntimeError("Choose a private database location")
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    return path


def files(store, key):
    root = directory(store)
    return root/key, root/(key+".jpg")


def decode(source, preview):
    # Bound simultaneous full-size decodes on small pilot hosts.
    with decoders, warnings.catch_warnings():
        warnings.simplefilter("ignore",Image.DecompressionBombWarning)
        try:
            with Image.open(source,formats=[x for x in formats if x in Image.registered_extensions().values()]) as img:
                if img.width*img.height>MAX_PIXELS or getattr(img,"is_animated",False):
                    raise HTTPException(422,"Use a still screenshot up to 100 megapixels")
                fmt=img.format
                img.thumbnail((1920,1920))
                small=ImageOps.exif_transpose(img).convert("RGB")
                small.info.clear()
                small.save(preview,"JPEG",quality=90)
                return fmt
        except (Image.DecompressionBombError,OSError,ValueError,SyntaxError,OverflowError) as exc:
            raise HTTPException(422,"Use a readable PNG, JPEG, WebP or HEIC screenshot") from exc


@contextmanager
def stage(store, images):
    staged=[]
    paths=[]
    try:
        for upload in images:
            if not isinstance(upload,UploadFile) or not upload.size or upload.size>MAX_FILE:
                raise HTTPException(413,"Each screenshot must be between 1 byte and 50 MiB")
            key=uuid4().hex
            original,preview=files(store,key)
            paths.extend([original,preview])
            upload.file.seek(0)
            with original.open("xb") as out:
                shutil.copyfileobj(upload.file,out)
            with original.open("rb") as src:
                digest=file_digest(src,"sha256").hexdigest()
            fmt=decode(original,preview)
            staged.append((key,digest,upload.size,fmt))
        yield staged
    except BaseException:
        for path in paths:
            path.unlink(missing_ok=True)
        raise


async def multipart(request, save):
    if not request.headers.get("content-type","").startswith("multipart/form-data"):
        raise HTTPException(415,"Expected a screenshot form")
    length=request.headers.get("content-length","")
    if not length.isdecimal() or len(length)>10 or int(length)>MAX_BODY:
        raise HTTPException(413,"Send up to three screenshots of 50 MiB each")
    if not uploads.acquire(blocking=False):
        raise HTTPException(429,"Other screenshots are uploading. Retry in a moment.")
    try:
        async with request.form(max_files=3,max_fields=1,max_part_size=8192) as form:
            images=form.getlist("image")
            if not 1<=len(images)<=3 or not isinstance(form.get("claim"),str):
                raise HTTPException(422,"Attach one to three screenshots")
            return await run_in_threadpool(save,form["claim"],images)
    finally:
        uploads.release()
