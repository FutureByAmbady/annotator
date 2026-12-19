#!/usr/bin/env python3
"""Lightweight local Entomologist Annotation Server."""

import io
import json
import os
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

APP_DIR = Path(__file__).resolve().parent
LOCAL_IMAGE_DIR = Path(r"E:\Aphid Datas\uploads\PI5-001")
IMAGE_DIR = LOCAL_IMAGE_DIR if LOCAL_IMAGE_DIR.exists() else (APP_DIR / "images")
DATA_ROOT = Path(r"E:\Aphid Datas") if LOCAL_IMAGE_DIR.exists() else (APP_DIR / "data")
ANN_DIR = DATA_ROOT / "annotations"
YOLO_DIR = DATA_ROOT / "yolo_labels"
CLASS_IDS = {"aphid": 0, "large": 1, "unsure": 2}


def list_images():
    if not IMAGE_DIR.exists():
        return []
    return sorted([p.name for p in IMAGE_DIR.glob("*.jpg")], reverse=True)


class Handler(BaseHTTPRequestHandler):
    def _json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            html = (APP_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if self.path == "/images.json":
            data = (APP_DIR / "images.json").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if self.path == "/api/images":
            imgs = list_images()
            reviewed = {p.stem for p in ANN_DIR.glob("*.json")} if ANN_DIR.exists() else set()
            self._json({"images": [{"name": n, "reviewed": Path(n).stem in reviewed} for n in imgs]})
            return

        if self.path.startswith("/api/annotation/"):
            name = unquote(self.path.split("/api/annotation/", 1)[1])
            ann_file = ANN_DIR / f"{Path(name).stem}.json"
            if ann_file.exists():
                self._json(json.loads(ann_file.read_text(encoding="utf-8")))
            else:
                self._json({"image": name, "boxes": [], "annotator": ""})
            return

        if self.path == "/api/export.zip":
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                if ANN_DIR.exists():
                    for p in sorted(ANN_DIR.glob("*.json")):
                        zf.write(p, f"annotations/{p.name}")
                if YOLO_DIR.exists():
                    for p in sorted(YOLO_DIR.glob("*.txt")):
                        zf.write(p, f"yolo_labels/{p.name}")
            data = buf.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="aphid_labels.zip"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if self.path.startswith("/images/"):
            name = unquote(self.path.split("/images/", 1)[1])
            img_path = IMAGE_DIR / name
            if img_path.exists():
                data = img_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

        self.send_error(404)

    def do_POST(self):
        if self.path == "/api/annotation":
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            name = payload["image"]
            boxes = payload.get("boxes", [])
            ANN_DIR.mkdir(parents=True, exist_ok=True)
            YOLO_DIR.mkdir(parents=True, exist_ok=True)

            ann_file = ANN_DIR / f"{Path(name).stem}.json"
            ann_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")

            # Export YOLO normalized format: class_id cx cy w h
            yolo_lines = []
            for b in boxes:
                cid = CLASS_IDS.get(b.get("label", "aphid"), 0)
                yolo_lines.append(f"{cid} {b['cx']:.6f} {b['cy']:.6f} {b['w']:.6f} {b['h']:.6f}")
            (YOLO_DIR / f"{Path(name).stem}.txt").write_text("\n".join(yolo_lines), encoding="utf-8")

            self._json({"ok": True, "saved": str(ann_file), "count": len(boxes)})
            return
        self.send_error(404)


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8780"))
    host = "0.0.0.0" if os.getenv("PORT") else "127.0.0.1"
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Entomologist Annotator running at http://{host}:{port}/", flush=True)
    server.serve_forever()
