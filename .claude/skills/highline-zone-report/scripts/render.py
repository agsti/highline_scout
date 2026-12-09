"""Render a ranked zone report and its sourced local context as offline HTML."""

import argparse
import base64
import html
import json
from pathlib import Path
from urllib.parse import urlsplit


def image_data(path):
    types = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp"}
    media = types[path.suffix.lower()]
    return f"data:image/{media};base64," + base64.b64encode(path.read_bytes()).decode()


def load_context(args):
    context = json.loads(args.context.read_text())
    for item in context:
        photo = item.get("photo", {})
        if photo.get("file"):
            required = ("alt", "caption", "creator", "source", "license", "license_url")
            if not all(photo.get(key) for key in required):
                raise ValueError(
                    "Embedded photos require alt text, a caption and full credit."
                )
            photo["image"] = image_data(args.context.parent / photo["file"])
    return context


def load_map(args):
    data = {"boundarySource": args.boundary_source, "reliefSource": args.relief_source}
    if args.boundary:
        data["boundary"] = json.loads(args.boundary.read_text())
    if args.relief:
        relief = json.loads(args.relief.read_text())
        relief["image"] = image_data(args.relief.parent / relief.pop("file"))
        data["relief"] = relief
    if args.places:
        data["places"] = json.loads(args.places.read_text())
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("context", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--title", default="Highest highline scouting zones")
    parser.add_argument("--boundary", type=Path)
    parser.add_argument("--boundary-source")
    parser.add_argument("--relief", type=Path)
    parser.add_argument("--relief-source")
    parser.add_argument("--places", type=Path)
    args = parser.parse_args()
    layers = [(args.boundary, args.boundary_source), (args.relief, args.relief_source)]
    for path, url in layers:
        if path and (not url or urlsplit(url).scheme not in {"http", "https"}):
            parser.error("Provide an HTTP(S) source URL for each supplied map layer.")
    report = json.loads(args.report.read_text())
    report["context"] = load_context(args)
    if len(report["context"]) != len(report["zones"]):
        parser.error("Supply one context object for each ranked zone.")
    report["map"] = load_map(args)
    leaflet = Path("frontend/node_modules/leaflet/dist")
    template = Path(__file__).with_name("report.html").read_text()
    page = template.replace("{{TITLE}}", html.escape(args.title))
    page = page.replace("{{LEAFLET_CSS}}", (leaflet / "leaflet.css").read_text())
    script = (leaflet / "leaflet.js").read_text().split("//# sourceMappingURL=")[0]
    page = page.replace("{{LEAFLET_JS}}", script)
    page = page.replace("{{REPORT}}", json.dumps(report).replace("<", "\\u003c"))
    args.output.write_text(page)


if __name__ == "__main__":
    main()
