"""Flask entry point for the IntelliScan local web application."""

import re
from os import getenv
from pathlib import Path
from tempfile import SpooledTemporaryFile
from uuid import UUID, uuid4
from zipfile import ZipFile

import cv2
import numpy as np
from flask import Flask, render_template, request, send_file, send_from_directory, url_for
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from werkzeug.utils import secure_filename

from core.document_detection import detect_document_proposed
from core.interpolation import resize_to_max_dimension
from core.preprocessing import (
    black_ink_scan,
    black_white_scan,
    deskew_document,
    enhance_scan,
    grayscale_opencv,
    rectify_document,
    coloured_ink_support,
)
from utils.image_io import SUPPORTED_FORMATS, load_image, save_image


DEFAULT_MAX_UPLOAD_BYTES = 10 * 1024 * 1024
DEFAULT_MAX_PIXELS = 20_000_000
EXPORT_MODES = {"colour": "colour", "gray": "grayscale", "bw": "black-and-white", "ink": "black-ink"}
EXPORT_SCAN = re.compile(r"[0-9a-f]{32}_[0-9a-f]{32}_(?:manual|enhanced)\.png")


def save_scan_modes(scan, scan_path):
    gray = grayscale_opencv(scan)
    urls = {"colour": url_for("media", folder="processed", filename=scan_path.name)}
    colour_ink = coloured_ink_support(scan)
    for label, image in (("gray", gray), ("bw", black_white_scan(gray, colour_ink)),
                         ("ink", black_ink_scan(gray, colour_ink))):
        path = scan_path.with_name(f"{scan_path.stem}_{label}.png")
        save_image(path, image, source_path=scan_path)
        urls[label] = url_for("media", folder="processed", filename=path.name)
    return urls


def folder_order(name):
    return tuple(int(part) if index % 2 else part
                 for index, part in enumerate(re.split(r"([0-9]+)", name.casefold())))


def create_app(test_config=None):
    local_data = getenv("LOCALAPPDATA") or (Path.home() / ".local" / "share")
    data_directory = (Path(local_data) / "IntelliScan").resolve()
    app = Flask(__name__, instance_path=str(data_directory), instance_relative_config=True)
    app.config.from_mapping(
        MAX_CONTENT_LENGTH=128 * 1024 * 1024,
        MAX_IMAGE_BYTES=DEFAULT_MAX_UPLOAD_BYTES,
        MAX_FOLDER_FILES=100,
        MAX_IMAGE_PIXELS=DEFAULT_MAX_PIXELS,
        UPLOAD_FOLDER=Path(app.instance_path) / "uploads",
        PROCESSED_FOLDER=Path(app.instance_path) / "processed",
    )
    if test_config:
        app.config.update(test_config)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["PROCESSED_FOLDER"]).mkdir(parents=True, exist_ok=True)

    def upload_result(*, pages=None, error=None, status=200):
        if request.accept_mimetypes.best_match(["text/html", "application/json"]) == "application/json":
            return ({"error": error} if error else {"pages": pages}), status
        return render_template("index.html", pages=pages or [], error=error), status

    @app.errorhandler(413)
    def request_too_large(_error):
        limit = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        return upload_result(error=f"Upload is too large. The combined limit is {limit} MB.", status=413)

    def scan_upload(upload, original_name):
        if Path(original_name).suffix.lower() not in SUPPORTED_FORMATS:
            return {"original_name": original_name, "error": "Unsupported image format."}, 400
        limit = app.config["MAX_IMAGE_BYTES"]
        data = upload.read(limit + 1)
        if not data:
            return {"original_name": original_name, "error": "The uploaded file is empty."}, 400
        if len(data) > limit:
            return {"original_name": original_name, "error": f"Image exceeds the {limit // (1024 * 1024)} MB file limit."}, 413
        encoded = np.frombuffer(data, dtype=np.uint8)
        try:
            image = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        except cv2.error:
            image = None
        if image is None or image.size == 0:
            return {"original_name": original_name, "error": "The uploaded file is not a readable image."}, 400
        if image.shape[0] * image.shape[1] > app.config["MAX_IMAGE_PIXELS"]:
            return {"original_name": original_name, "error": "Image dimensions are too large."}, 400
        try:
            return scan_page(image, original_name), 200
        except (OSError, ValueError, cv2.error):
            app.logger.exception("Unable to process uploaded image")
            return {"original_name": original_name, "error": "Could not process this image."}, 500

    def scan_page(image, original_name):
        token = uuid4().hex
        original_path = Path(app.config["UPLOAD_FOLDER"]) / f"{token}_original.png"
        processed_path = Path(app.config["PROCESSED_FOLDER"]) / f"{token}_detected.png"
        thumbnail_path = processed_path.parent / "thumbnails" / f"{token}.jpg"
        save_image(original_path, image, overwrite=False)
        thumbnail, _ = resize_to_max_dimension(image, 144)
        save_image(thumbnail_path, thumbnail)
        detection = detect_document_proposed(image)
        preview = image.copy()
        scan_url = correction_error = None
        scan_modes = None
        if detection["corners"] is not None:
            try:
                scan = rectify_document(image, detection["corners"], app.config["MAX_IMAGE_PIXELS"])
            except ValueError as exc:
                correction_error = str(exc)
            else:
                scan_path = processed_path.with_name(f"{token}_rectified.png")
                save_image(scan_path, scan, source_path=original_path, overwrite=False)
                scan_url = url_for("media", folder="processed", filename=scan_path.name)
                scan_modes = save_scan_modes(scan, scan_path)
            cv2.polylines(preview, [np.rint(detection["corners"]).astype(np.int32)], True, (0, 0, 255), 4)
        save_image(processed_path, preview, source_path=original_path, overwrite=False)
        return dict(
            original_url=url_for("media", folder="uploads", filename=original_path.name),
            processed_url=url_for("media", folder="processed", filename=processed_path.name),
            thumbnail_url=url_for("media", folder="processed", filename=f"thumbnails/{thumbnail_path.name}"),
            adjust_url=url_for("adjust", token=UUID(token)),
            detection_found=detection["corners"] is not None,
            review_required=detection.get("review_required", True),
            original_name=original_name,
            scan_url=scan_url,
            scan_modes=scan_modes,
            width=image.shape[1], height=image.shape[0],
            corners=detection["corners"].tolist() if detection["corners"] is not None else None,
            correction_error=correction_error,
        )

    @app.route("/", methods=("GET", "POST"))
    def index():
        if request.method == "GET":
            return render_template("index.html")
        upload = request.files.get("image")
        if upload is None or not upload.filename:
            return upload_result(error="Choose an image before uploading.", status=400)
        name = upload.filename.replace("\\", "/").rsplit("/", 1)[-1]
        page, status = scan_upload(upload, name)
        if status != 200:
            return upload_result(error=page["error"], status=status)
        return upload_result(pages=[page])

    @app.post("/folder")
    def scan_folder():
        uploads = [upload for upload in request.files.getlist("folder") if upload.filename]
        if not uploads:
            return upload_result(error="Choose a folder containing document photos.", status=400)
        named = [(upload.filename.replace("\\", "/"), upload) for upload in uploads]
        limit = app.config["MAX_FOLDER_FILES"]
        if sum(Path(name).suffix.lower() in SUPPORTED_FORMATS for name, _ in named) > limit:
            return upload_result(error=f"Choose a folder with at most {limit} supported images.", status=413)
        named.sort(key=lambda item: (folder_order(item[0]), item[0]))
        return upload_result(pages=[scan_upload(upload, name)[0] for name, upload in named])

    @app.post("/adjust/<uuid:token>")
    def adjust(token):
        original = Path(app.config["UPLOAD_FOLDER"]) / f"{token.hex}_original.png"
        if not original.is_file():
            return {"error": "Upload not found. Please upload the image again."}, 404
        try:
            image = load_image(original)
        except (OSError, ValueError, cv2.error):
            return {"error": "The original image could not be read."}, 400
        payload = request.get_json(silent=True)
        rotation = payload.get("rotation", 0) if isinstance(payload, dict) else 0
        if type(rotation) is not int or rotation not in (0, 90, 180, 270):
            return {"error": "Choose a rotation of 0, 90, 180 or 270 degrees."}, 400
        try:
            points = np.asarray(payload.get("corners") if isinstance(payload, dict) else payload, dtype=np.float32)
            if points.shape != (4, 2) or np.any(points < 0) or np.any(points > [image.shape[1]-1, image.shape[0]-1]):
                raise ValueError("Place all four corners inside the image.")
            scan = rectify_document(image, points, app.config["MAX_IMAGE_PIXELS"])
        except (TypeError, ValueError, OverflowError):
            return {"error": "Place four distinct corners around the page in clockwise order."}, 400
        if rotation:
            rotation_code = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}
            scan = cv2.rotate(scan, rotation_code[rotation])
        scan, deskew = deskew_document(scan, app.config["MAX_IMAGE_PIXELS"])
        revision = uuid4()
        output = Path(app.config["PROCESSED_FOLDER"]) / f"{token.hex}_{revision.hex}_manual.png"
        save_image(output, scan, source_path=original, overwrite=False)
        return {"url": url_for("media", folder="processed", filename=output.name),
                "scan_modes": save_scan_modes(scan, output), "rotation": rotation, "deskew": deskew,
                "enhance_url": url_for("enhance_page", token=token, revision=revision)}

    @app.post("/enhance/<uuid:token>/<uuid:revision>")
    def enhance_page(token, revision):
        folder = Path(app.config["PROCESSED_FOLDER"])
        corrected = folder / f"{token.hex}_{revision.hex}_manual.png"
        if not corrected.is_file():
            return {"error": "Confirm the page corners before enhancing it."}, 404
        source = corrected
        if request.is_json:
            payload = request.get_json(silent=True)
            filename = payload.get("source") if isinstance(payload, dict) else None
            if not isinstance(filename, str) or not re.fullmatch(rf"{revision.hex}_[0-9a-f]{{32}}_enhanced\.png", filename):
                return {"error": "Choose an enhanced preview from this page."}, 400
            source = folder / filename
            if not source.is_file():
                return {"error": "The selected enhanced image is unavailable."}, 404
        try:
            scan = load_image(source)
            result = enhance_scan(scan)
            output = folder / f"{revision.hex}_{uuid4().hex}_enhanced.png"
            save_image(output, result, source_path=source)
            return {"scan_modes": save_scan_modes(result, output)}
        except (OSError, ValueError, cv2.error):
            app.logger.exception("Unable to enhance confirmed scan")
            return {"error": "Could not enhance this page. The corrected scan is still available."}, 500

    @app.route("/media/<folder>/<path:filename>")
    def media(folder, filename):
        directories = {"uploads": app.config["UPLOAD_FOLDER"], "processed": app.config["PROCESSED_FOLDER"]}
        if folder not in directories:
            return "Not found", 404
        return send_from_directory(directories[folder], filename)

    @app.post("/export/pdf", defaults={"export_type": "pdf"})
    @app.post("/export/scans", defaults={"export_type": "zip"})
    def export_scans(export_type):
        pages = request.get_json(silent=True)
        if not isinstance(pages, list) or not pages:
            return {"error": "Confirm at least one page before exporting."}, 400
        folder = Path(app.config["PROCESSED_FOLDER"])
        files = []
        for number, page in enumerate(pages, 1):
            if not isinstance(page, dict):
                return {"error": f"Invalid export settings for page {number}."}, 400
            filename, mode, name = page.get("scan"), page.get("mode"), page.get("name")
            if (not isinstance(filename, str) or not EXPORT_SCAN.fullmatch(filename)
                    or not isinstance(mode, str) or mode not in EXPORT_MODES or not isinstance(name, str)):
                return {"error": f"Invalid export settings for page {number}."}, 400
            source = folder / filename
            if mode != "colour":
                source = source.with_name(f"{source.stem}_{mode}.png")
            if not source.is_file():
                return {"error": f"The saved {EXPORT_MODES[mode]} scan for page {number} is unavailable."}, 404
            stem = secure_filename(Path(name.replace("\\", "/")).stem)[:96] or "scan"
            files.append((source, f"{number:03d}_{stem}-{EXPORT_MODES[mode]}.png"))

        output = SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
        try:
            if export_type == "pdf":
                document = Canvas(output, pagesize=A4, pageCompression=1)
                document.setTitle("IntelliScan scans")
                page_width, page_height = A4
                for source, _ in files:
                    image = ImageReader(str(source))
                    width, height = image.getSize()
                    scale = min(page_width / width, page_height / height)
                    scan_width, scan_height = width * scale, height * scale
                    document.drawImage(
                        image,
                        (page_width - scan_width) / 2,
                        (page_height - scan_height) / 2,
                        width=scan_width,
                        height=scan_height,
                    )
                    document.showPage()
                document.save()
                mime = "application/pdf"
                name = f"{Path(files[0][1]).stem.removeprefix('001_')}.pdf" if len(files) == 1 else "intelliscan-scans.pdf"
            else:
                # Keep the encoded PNG bytes intact in the archive.
                with ZipFile(output, "w") as bundle:
                    for source, filename in files:
                        bundle.write(source, filename)
                mime, name = "application/zip", "intelliscan-scans.zip"
            output.seek(0)
            return send_file(output, mimetype=mime, as_attachment=True, download_name=name)
        except (OSError, ValueError):
            output.close()
            app.logger.exception("Unable to export scans")
            return {"error": "Could not export the selected scans."}, 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=False)
