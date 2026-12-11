# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Strict allowlist SVG sanitizer and layer extractor for the SVG Layer Viewer.

NB3 ``task="svg_layering"`` outputs Photoshop/Figma-style layered SVGs containing
``<defs>`` (filters, reusable cutout ``<g>`` / ``<image data:image/...>`` assets)
and stacked top-level ``<g id="layer-...">`` groups.

To inspect and toggle layers safely in the browser without weakening ``/media``
sandbox headers or exposing the app to stored XSS / XXE:
1. Reject any XML containing ``<!DOCTYPE`` or ``<!ENTITY`` before parsing.
2. Walk the XML tree using a strict static-SVG tag and attribute allowlist
   (dropping ``<script>``, ``<foreignObject>``, ``<a>``, ``<style>``, animation
   tags, all ``on*`` event handlers, ``javascript:`` URLs, and external URLs).
3. Restrict ``href`` / ``xlink:href`` strictly to local ``#fragment`` IDs or
   base64 raster data URIs (``data:image/(png|jpeg|webp);base64,...``) on
   ``<image>`` / ``<feImage>``.
4. Return structured top-level layer metadata, per-def sanitized markup (sent
   once to avoid duplicating multi-MB base64 payloads), and each layer's
   transitive ``referencedDefIds`` so the client can render both 2D Composite
   and 3D Exploded views inside scriptless ``<iframe sandbox="" srcdoc>`` frames
   and export isolated per-layer ``.svg`` / extracted raster cutouts.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
XML_NS = "http://www.w3.org/XML/1998/namespace"

MAX_SVG_INSPECT_BYTES = 25 * 1024 * 1024  # 25 MiB cap before XML parsing

_FORBIDDEN_XML_DECL_RE = re.compile(r"<!\s*(?:doctype|entity)\b", re.IGNORECASE)
_LOCAL_FRAGMENT_RE = re.compile(r"^#[A-Za-z_][A-Za-z0-9_.:-]*$")
_SAFE_RASTER_DATA_URI_RE = re.compile(
    r"^data:image/(png|jpeg|jpg|webp);base64,[A-Za-z0-9+/=\s]+$",
    re.IGNORECASE,
)
_URL_FUNC_RE = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.IGNORECASE)
_UNSAFE_CSS_RE = re.compile(
    r"(?:javascript\s*:|expression\s*\(|@import|behavior\s*:|-moz-binding)",
    re.IGNORECASE,
)
_SAFE_ID_CLEAN_RE = re.compile(r"[^A-Za-z0-9_.:-]+")
_NUMERIC_PREFIX_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)")

_ALLOWED_SVG_TAGS: frozenset[str] = frozenset(
    {
        # Structure & text
        "svg",
        "defs",
        "g",
        "use",
        "symbol",
        "title",
        "desc",
        "path",
        "rect",
        "circle",
        "ellipse",
        "line",
        "polyline",
        "polygon",
        "text",
        "tspan",
        "textPath",
        "image",
        # Paint servers, clipping, masking
        "clipPath",
        "mask",
        "pattern",
        "marker",
        "linearGradient",
        "radialGradient",
        "stop",
        # Filter primitives (used by NB3 drop shadows, outlines, glows)
        "filter",
        "feBlend",
        "feColorMatrix",
        "feComponentTransfer",
        "feFuncR",
        "feFuncG",
        "feFuncB",
        "feFuncA",
        "feComposite",
        "feConvolveMatrix",
        "feDiffuseLighting",
        "feDisplacementMap",
        "feDropShadow",
        "feFlood",
        "feGaussianBlur",
        "feImage",
        "feMerge",
        "feMergeNode",
        "feMorphology",
        "feOffset",
        "feSpecularLighting",
        "feTile",
        "feTurbulence",
        "feDistantLight",
        "fePointLight",
        "feSpotLight",
    },
)

_VECTOR_PRIMITIVE_TAGS: frozenset[str] = frozenset(
    {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"},
)

_RASTER_HREF_TAGS: frozenset[str] = frozenset({"image", "feImage"})
_FRAGMENT_HREF_TAGS: frozenset[str] = frozenset(
    {
        "use",
        "linearGradient",
        "radialGradient",
        "pattern",
        "textPath",
        "filter",
        "image",
        "feImage",
    },
)

_URL_REFERENCE_ATTRS: frozenset[str] = frozenset(
    {
        "fill",
        "stroke",
        "filter",
        "clip-path",
        "mask",
        "marker-start",
        "marker-mid",
        "marker-end",
    },
)

_ALLOWED_SVG_ATTRS: frozenset[str] = frozenset(
    {
        "id",
        "class",
        "viewBox",
        "width",
        "height",
        "x",
        "y",
        "x1",
        "y1",
        "x2",
        "y2",
        "cx",
        "cy",
        "r",
        "rx",
        "ry",
        "dx",
        "dy",
        "d",
        "points",
        "transform",
        "transform-origin",
        "preserveAspectRatio",
        "fill",
        "fill-opacity",
        "fill-rule",
        "stroke",
        "stroke-width",
        "stroke-linecap",
        "stroke-linejoin",
        "stroke-miterlimit",
        "stroke-dasharray",
        "stroke-dashoffset",
        "stroke-opacity",
        "opacity",
        "color",
        "display",
        "visibility",
        "clip-path",
        "clip-rule",
        "mask",
        "filter",
        "mix-blend-mode",
        "isolation",
        "font-family",
        "font-size",
        "font-weight",
        "font-style",
        "font-variant",
        "text-anchor",
        "dominant-baseline",
        "alignment-baseline",
        "letter-spacing",
        "word-spacing",
        "text-decoration",
        "textLength",
        "lengthAdjust",
        "startOffset",
        "offset",
        "stop-color",
        "stop-opacity",
        "gradientUnits",
        "gradientTransform",
        "spreadMethod",
        "fx",
        "fy",
        "fr",
        "patternUnits",
        "patternContentUnits",
        "patternTransform",
        "clipPathUnits",
        "maskUnits",
        "maskContentUnits",
        "filterUnits",
        "primitiveUnits",
        "in",
        "in2",
        "result",
        "stdDeviation",
        "operator",
        "radius",
        "k1",
        "k2",
        "k3",
        "k4",
        "flood-color",
        "flood-opacity",
        "mode",
        "type",
        "values",
        "edgeMode",
        "kernelMatrix",
        "order",
        "divisor",
        "bias",
        "targetX",
        "targetY",
        "preserveAlpha",
        "surfaceScale",
        "specularConstant",
        "specularExponent",
        "diffuseConstant",
        "scale",
        "xChannelSelector",
        "yChannelSelector",
        "baseFrequency",
        "numOctaves",
        "seed",
        "stitchTiles",
        "azimuth",
        "elevation",
        "pointsAtX",
        "pointsAtY",
        "pointsAtZ",
        "limitingConeAngle",
        "slope",
        "intercept",
        "amplitude",
        "exponent",
        "tableValues",
        "markerWidth",
        "markerHeight",
        "refX",
        "refY",
        "orient",
        "markerUnits",
        "marker-start",
        "marker-mid",
        "marker-end",
        "paint-order",
        "shape-rendering",
        "image-rendering",
        "text-rendering",
        "color-interpolation",
        "color-interpolation-filters",
        "vector-effect",
        "overflow",
        "style",
        "href",
        "aria-label",
    },
)


class SvgSanitizationError(ValueError):
    """Raised when an SVG payload is malformed, oversized, or contains forbidden XML."""


def _local_name(tag_or_attr: str) -> str:
    if "}" in tag_or_attr:
        return tag_or_attr.rsplit("}", 1)[1]
    return tag_or_attr


def _sanitize_style_attr(raw_style: str) -> str:
    """Keep only safe CSS declarations inside an inline ``style`` attribute."""
    safe_decls: list[str] = []
    for chunk in raw_style.split(";"):
        part = chunk.strip()
        if not part or ":" not in part:
            continue
        if _UNSAFE_CSS_RE.search(part):
            continue
        # Reject any url(...) unless every reference is strictly local (#id).
        urls = _URL_FUNC_RE.findall(part)
        if any(not _LOCAL_FRAGMENT_RE.fullmatch(target.strip()) for _, target in urls):
            continue
        safe_decls.append(part)
    return "; ".join(safe_decls)


def _sanitize_href(tag: str, raw_val: str) -> str | None:
    """Validate an ``href`` / ``xlink:href`` value for a given SVG tag."""
    val = (raw_val or "").strip()
    if not val:
        return None
    if tag in _FRAGMENT_HREF_TAGS and _LOCAL_FRAGMENT_RE.fullmatch(val):
        return val
    if tag in _RASTER_HREF_TAGS and _SAFE_RASTER_DATA_URI_RE.fullmatch(val):
        return val
    return None


def _sanitize_element(elem: ET.Element) -> ET.Element | None:
    """Recursively copy ``elem`` retaining only allowlisted tags and attributes."""
    tag = _local_name(elem.tag)
    if tag not in _ALLOWED_SVG_TAGS:
        return None

    clean = ET.Element(tag)
    if elem.text:
        clean.text = elem.text

    for raw_key, raw_val in elem.attrib.items():
        attr = _local_name(raw_key)
        if attr.lower().startswith("on"):
            continue
        # Preserve xml:space on text elements
        if raw_key == f"{{{XML_NS}}}space":
            if raw_val in ("default", "preserve"):
                clean.set("xml:space", raw_val)
            continue
        if attr not in _ALLOWED_SVG_ATTRS:
            continue

        val = str(raw_val)
        if attr == "href":
            safe_href = _sanitize_href(tag, val)
            if safe_href is not None:
                clean.set("href", safe_href)
            continue

        if attr == "style":
            safe_style = _sanitize_style_attr(val)
            if safe_style:
                clean.set("style", safe_style)
            continue

        if attr in _URL_REFERENCE_ATTRS and "url(" in val.lower():
            urls = _URL_FUNC_RE.findall(val)
            if not urls or any(
                not _LOCAL_FRAGMENT_RE.fullmatch(target.strip()) for _, target in urls
            ):
                continue

        if attr == "id":
            cleaned_id = _SAFE_ID_CLEAN_RE.sub("-", val.strip()).strip("-")
            if cleaned_id:
                clean.set("id", cleaned_id)
            continue

        clean.set(attr, val)

    for child in elem:
        sanitized_child = _sanitize_element(child)
        if sanitized_child is not None:
            if child.tail:
                sanitized_child.tail = child.tail
            clean.append(sanitized_child)

    return clean


def _parse_numeric_dim(val: str | None) -> float | None:
    if not val:
        return None
    match = _NUMERIC_PREFIX_RE.match(val)
    if not match:
        return None
    num = float(match.group(1))
    return num if num > 0 else None


def _extract_viewbox_and_dims(root: ET.Element) -> tuple[str, float, float]:
    vb = (root.get("viewBox") or "").strip()
    vb_w: float | None = None
    vb_h: float | None = None
    if vb:
        parts = re.split(r"[\s,]+", vb)
        if len(parts) == 4:
            try:
                w_val = float(parts[2])
                h_val = float(parts[3])
                if w_val > 0 and h_val > 0:
                    vb_w, vb_h = w_val, h_val
            except ValueError:
                vb = ""

    w = _parse_numeric_dim(root.get("width")) or vb_w or 1024.0
    h = _parse_numeric_dim(root.get("height")) or vb_h or 1024.0
    if not vb:
        vb = f"0 0 {int(round(w))} {int(round(h))}"
    return vb, w, h


def _humanize_layer_label(layer_id: str, index: int) -> str:
    """Turn ``layer-foreground`` or ``text_headline_1`` into a readable UI label."""
    stripped = re.sub(r"^layer[-_]+", "", layer_id, flags=re.IGNORECASE)
    stripped = re.sub(r"[-_]+", " ", stripped).strip()
    if not stripped:
        return f"Layer {index + 1}"
    return " ".join(word.capitalize() for word in stripped.split())


def _direct_referenced_ids(elem: ET.Element) -> set[str]:
    """Return local ``#id`` references found directly inside ``elem``'s subtree."""
    refs: set[str] = set()
    for node in elem.iter():
        href = node.get("href") or ""
        if href.startswith("#") and len(href) > 1:
            refs.add(href[1:])
        for attr in (*_URL_REFERENCE_ATTRS, "style"):
            val = node.get(attr) or ""
            if "url(" in val.lower():
                for _, target in _URL_FUNC_RE.findall(val):
                    t = target.strip()
                    if t.startswith("#") and len(t) > 1:
                        refs.add(t[1:])
    return refs


def _transitive_referenced_def_ids(
    root_elem: ET.Element,
    defs_by_id: dict[str, ET.Element],
) -> list[str]:
    """Resolve all ``<defs>`` IDs transitively referenced by ``root_elem``."""
    visited: list[str] = []
    seen: set[str] = set()
    queue = list(_direct_referenced_ids(root_elem))
    while queue:
        ref_id = queue.pop(0)
        if ref_id in seen or ref_id not in defs_by_id:
            continue
        seen.add(ref_id)
        visited.append(ref_id)
        for nested in _direct_referenced_ids(defs_by_id[ref_id]):
            if nested not in seen:
                queue.append(nested)
    return visited


def _inspect_layer_contents(
    layer_elem: ET.Element,
    referenced_defs: list[ET.Element],
) -> tuple[str, list[str], int, bool, str, str, str]:
    """Inspect a layer + its referenced defs for kind, badges, and extractable raster.

    Returns ``(kind, badges, element_count, has_filter, raster_mime, raster_ext, raster_source)``
    where ``raster_source`` is either ``"inline"`` or ``"def:<id>"`` or ``""``.
    """
    has_png = False
    has_jpeg = False
    has_webp = False
    has_vector = False
    has_text = False
    has_filter = False
    element_count = 0
    raster_mime = ""
    raster_ext = ""
    raster_source = ""

    def _scan_node(node: ET.Element, source_tag: str, count_primitives: bool) -> None:
        nonlocal has_png, has_jpeg, has_webp, has_vector, has_text, has_filter
        nonlocal element_count, raster_mime, raster_ext, raster_source

        tag = node.tag
        if node.get("filter") and "url(#" in (node.get("filter") or ""):
            has_filter = True
        if tag == "filter":
            has_filter = True
        if tag in _VECTOR_PRIMITIVE_TAGS:
            has_vector = True
            if count_primitives:
                element_count += 1
        elif tag == "text":
            has_text = True
            if count_primitives:
                element_count += 1
        elif tag == "use":
            if count_primitives:
                element_count += 1
        elif tag == "image":
            if count_primitives:
                element_count += 1
            href = (node.get("href") or "").strip()
            match = _SAFE_RASTER_DATA_URI_RE.match(href)
            if match:
                sub = match.group(1).lower()
                if sub == "png":
                    has_png = True
                    if not raster_mime:
                        raster_mime, raster_ext, raster_source = (
                            "image/png",
                            "png",
                            source_tag,
                        )
                elif sub in ("jpeg", "jpg"):
                    has_jpeg = True
                    if not raster_mime:
                        raster_mime, raster_ext, raster_source = (
                            "image/jpeg",
                            "jpg",
                            source_tag,
                        )
                elif sub == "webp":
                    has_webp = True
                    if not raster_mime:
                        raster_mime, raster_ext, raster_source = (
                            "image/webp",
                            "webp",
                            source_tag,
                        )

    for node in layer_elem.iter():
        _scan_node(node, "inline", count_primitives=True)
    for def_elem in referenced_defs:
        def_id = def_elem.get("id") or ""
        for node in def_elem.iter():
            _scan_node(node, f"def:{def_id}", count_primitives=False)

    badges: list[str] = []
    if has_png:
        badges.append("Cutout PNG")
    elif has_jpeg:
        badges.append("JPEG")
    elif has_webp:
        badges.append("WebP")
    if has_vector:
        badges.append("Vector")
    if has_text:
        badges.append("Text")
    if has_filter:
        badges.append("Filter")

    has_raster = has_png or has_jpeg or has_webp
    if has_text and not has_raster and not has_vector:
        kind = "text"
    elif has_raster and not has_vector and not has_text:
        kind = "raster"
    elif has_vector and not has_raster and not has_text:
        kind = "vector"
    else:
        kind = "composite"

    return (
        kind,
        badges,
        max(element_count, 1),
        has_filter,
        raster_mime,
        raster_ext,
        raster_source,
    )


def _serialize_elem(elem: ET.Element) -> str:
    return ET.tostring(elem, encoding="unicode", method="xml")


@dataclass
class SanitizedSvgLayer:
    """Metadata and sanitized markup for a single top-level SVG layer."""

    id: str
    label: str
    index: int
    kind: str
    badges: list[str]
    element_count: int
    has_filter: bool
    referenced_def_ids: list[str]
    raster_mime: str
    raster_ext: str
    raster_source: str
    markup: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize layer metadata and markup for JSON API responses."""
        return {
            "id": self.id,
            "label": self.label,
            "index": self.index,
            "kind": self.kind,
            "badges": self.badges,
            "elementCount": self.element_count,
            "hasFilter": self.has_filter,
            "referencedDefIds": self.referenced_def_ids,
            "rasterMime": self.raster_mime,
            "rasterExt": self.raster_ext,
            "rasterSource": self.raster_source,
            "markup": self.markup,
        }


@dataclass
class SanitizedSvgDocument:
    """Sanitized layered SVG payload returned by ``/api/svg-layers``."""

    view_box: str
    width: float
    height: float
    defs_by_id: dict[str, str] = field(default_factory=dict)
    anonymous_defs: list[str] = field(default_factory=list)
    layers: list[SanitizedSvgLayer] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the sanitized SVG document for JSON API responses."""
        return {
            "viewBox": self.view_box,
            "width": self.width,
            "height": self.height,
            "layerCount": len(self.layers),
            "defsById": self.defs_by_id,
            "anonymousDefs": self.anonymous_defs,
            "layers": [layer.to_dict() for layer in self.layers],
        }


def parse_and_sanitize_svg_layers(svg_bytes: bytes) -> SanitizedSvgDocument:
    """Sanitize raw SVG bytes and decompose them into inspectable top-level layers.

    Raises ``SvgSanitizationError`` on empty, oversized, XXE/DOCTYPE, or
    non-SVG XML inputs.
    """
    if not svg_bytes:
        raise SvgSanitizationError("SVG payload is empty.")
    if len(svg_bytes) > MAX_SVG_INSPECT_BYTES:
        raise SvgSanitizationError(
            f"SVG payload exceeds maximum inspectable size ({MAX_SVG_INSPECT_BYTES // (1024 * 1024)} MB).",
        )

    text = svg_bytes.decode("utf-8", errors="replace")
    if _FORBIDDEN_XML_DECL_RE.search(text):
        raise SvgSanitizationError(
            "SVG payload contains forbidden DOCTYPE or ENTITY declarations.",
        )

    try:
        raw_root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise SvgSanitizationError(f"Malformed SVG XML: {exc}") from exc

    if _local_name(raw_root.tag) != "svg":
        raise SvgSanitizationError("Root XML element is not <svg>.")

    clean_root = _sanitize_element(raw_root)
    if clean_root is None:
        raise SvgSanitizationError("Could not sanitize root <svg> element.")

    view_box, width, height = _extract_viewbox_and_dims(clean_root)

    defs_elements_by_id: dict[str, ET.Element] = {}
    defs_by_id: dict[str, str] = {}
    anonymous_defs: list[str] = []
    raw_layers: list[ET.Element] = []

    for child in clean_root:
        if child.tag == "defs":
            for def_child in child:
                def_id = def_child.get("id")
                if def_id:
                    defs_elements_by_id[def_id] = def_child
                    defs_by_id[def_id] = _serialize_elem(def_child)
                else:
                    anonymous_defs.append(_serialize_elem(def_child))
        elif child.tag in ("title", "desc"):
            continue
        else:
            raw_layers.append(child)

    used_ids: set[str] = set()
    layers: list[SanitizedSvgLayer] = []
    for idx, child in enumerate(raw_layers):
        if child.tag == "g":
            layer_elem = child
        else:
            layer_elem = ET.Element("g")
            layer_elem.append(child)

        base_id = (layer_elem.get("id") or "").strip() or f"layer-{idx + 1}"
        layer_id = base_id
        suffix = 2
        while layer_id in used_ids:
            layer_id = f"{base_id}-{suffix}"
            suffix += 1
        used_ids.add(layer_id)
        layer_elem.set("id", layer_id)

        ref_def_ids = _transitive_referenced_def_ids(layer_elem, defs_elements_by_id)
        ref_def_elems = [defs_elements_by_id[d] for d in ref_def_ids]
        (
            kind,
            badges,
            element_count,
            has_filter,
            raster_mime,
            raster_ext,
            raster_source,
        ) = _inspect_layer_contents(layer_elem, ref_def_elems)

        layers.append(
            SanitizedSvgLayer(
                id=layer_id,
                label=_humanize_layer_label(layer_id, idx),
                index=idx,
                kind=kind,
                badges=badges,
                element_count=element_count,
                has_filter=has_filter,
                referenced_def_ids=ref_def_ids,
                raster_mime=raster_mime,
                raster_ext=raster_ext,
                raster_source=raster_source,
                markup=_serialize_elem(layer_elem),
            ),
        )

    return SanitizedSvgDocument(
        view_box=view_box,
        width=width,
        height=height,
        defs_by_id=defs_by_id,
        anonymous_defs=anonymous_defs,
        layers=layers,
    )
