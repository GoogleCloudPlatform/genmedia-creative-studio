/**
 * Copyright 2026 Google LLC
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

import { LitElement, css, html } from "https://cdn.jsdelivr.net/npm/lit/+esm";

const LAYER_ACCENTS = [
  "#4285f4",
  "#ea4335",
  "#34a853",
  "#fbbc04",
  "#ab47bc",
  "#00acc1",
  "#ff7043",
  "#5c6bc0",
];

const DATA_URI_EXTRACT_RE =
  /href="(data:image\/(png|jpeg|jpg|webp);base64,([A-Za-z0-9+/=\s]+))"/i;

class SvgLayerViewer extends LitElement {
  static styles = css`
    :host {
      display: block;
      width: 100%;
      box-sizing: border-box;
      color: var(--mesop-on-surface-color, #1f1f1f);
      font-family: inherit;
    }

    .shell {
      display: flex;
      flex-direction: column;
      gap: 12px;
      width: 100%;
    }

    .toolbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 10px 14px;
      border-radius: 12px;
      background: var(
        --mesop-surface-container-low-color,
        rgba(128, 128, 128, 0.08)
      );
      border: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.3));
    }

    .toolbar-group {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }

    .segmented {
      display: inline-flex;
      border-radius: 8px;
      overflow: hidden;
      border: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.35));
    }

    .seg-btn {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 12px;
      border: none;
      border-right: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.25));
      background: transparent;
      color: var(--mesop-on-surface-color, inherit);
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.15s ease;
    }

    .seg-btn:last-child {
      border-right: none;
    }

    .seg-btn:hover:not([active]) {
      background: var(
        --mesop-surface-container-high-color,
        rgba(128, 128, 128, 0.14)
      );
    }

    .seg-btn[active] {
      background: var(--mesop-primary-color, #1976d2);
      color: var(--mesop-on-primary-color, #ffffff);
      font-weight: 600;
    }

    .tool-btn {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 11px;
      border-radius: 8px;
      border: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.35));
      background: transparent;
      color: var(--mesop-on-surface-color, inherit);
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.15s ease, border-color 0.15s ease;
    }

    .tool-btn:hover:not(:disabled) {
      background: var(
        --mesop-surface-container-high-color,
        rgba(128, 128, 128, 0.16)
      );
    }

    .tool-btn.primary {
      background: var(--mesop-primary-color, #1976d2);
      color: var(--mesop-on-primary-color, #ffffff);
      border-color: var(--mesop-primary-color, #1976d2);
    }

    .tool-btn.primary:hover:not(:disabled) {
      filter: brightness(1.08);
    }

    .tool-btn:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }

    .tool-btn svg,
    .seg-btn svg,
    .icon-btn svg {
      width: 15px;
      height: 15px;
      fill: currentColor;
      flex-shrink: 0;
    }

    .slider-inline {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
      color: var(--mesop-on-surface-variant-color, #5f6368);
    }

    .slider-inline input[type="range"] {
      width: 78px;
      accent-color: var(--mesop-primary-color, #1976d2);
      cursor: pointer;
    }

    .workspace {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 310px;
      gap: 14px;
      align-items: stretch;
      width: 100%;
    }

    .workspace.compact {
      grid-template-columns: minmax(0, 1fr) 270px;
    }

    @media (max-width: 820px) {
      .workspace,
      .workspace.compact {
        grid-template-columns: minmax(0, 1fr);
      }
    }

    .stage {
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
      min-height: 400px;
      padding: 18px;
      border-radius: 12px;
      overflow: hidden;
      border: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.3));
    }

    .workspace.compact .stage {
      min-height: 340px;
    }

    .stage.backdrop-checkerboard {
      background: repeating-conic-gradient(
          rgba(128, 128, 128, 0.22) 0% 25%,
          rgba(128, 128, 128, 0.06) 0% 50%
        )
        50% / 20px 20px;
    }

    .stage.backdrop-light {
      background: #f8f9fa;
    }

    .stage.backdrop-dark {
      background: #14161a;
    }

    /* Unified 2D Composite <-> 3D Exploded Stack */
    .stage-viewport {
      width: 100%;
      min-height: 400px;
      display: flex;
      align-items: center;
      justify-content: center;
      perspective: 1200px;
      overflow: visible;
      box-sizing: border-box;
      transition: padding 0.3s ease;
    }

    .stage-viewport.mode-3d {
      min-height: 440px;
      padding: 44px 24px;
    }

    .layer-stack {
      position: relative;
      width: 100%;
      max-height: 68vh;
      transform-style: preserve-3d;
      transition: transform 0.35s cubic-bezier(0.2, 0.8, 0.2, 1),
        width 0.35s cubic-bezier(0.2, 0.8, 0.2, 1);
    }

    .layer-stack.mode-3d {
      width: min(72%, 440px);
    }

    .layer-plate {
      position: absolute;
      inset: 0;
      border-radius: 6px;
      border: 2px solid transparent;
      background: transparent;
      transition: transform 0.32s cubic-bezier(0.2, 0.8, 0.2, 1),
        opacity 0.16s ease, box-shadow 0.25s ease, border-color 0.2s ease;
      overflow: visible;
    }

    .layer-plate.is-hidden {
      visibility: hidden;
      pointer-events: none;
    }

    .layer-plate.mode-2d.is-hovered {
      border-color: var(--layer-accent, #4285f4);
      box-shadow: 0 0 0 1px var(--layer-accent, #4285f4);
    }

    .layer-plate.mode-3d {
      border-radius: 8px;
      border: 2px solid var(--layer-accent, #4285f4);
      background: rgba(255, 255, 255, 0.05);
      box-shadow: 0 12px 26px rgba(0, 0, 0, 0.28);
      cursor: pointer;
    }

    .layer-plate.mode-3d.is-hovered {
      box-shadow: 0 22px 42px rgba(0, 0, 0, 0.44);
      border-width: 3px;
    }

    .layer-plate.is-dimmed {
      opacity: 0.2 !important;
    }

    .plate-iframe {
      width: 100%;
      height: 100%;
      border: none;
      display: block;
      pointer-events: none;
      border-radius: 5px;
      background: transparent;
    }

    .plate-tag {
      position: absolute;
      top: 8px;
      left: 8px;
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 3px 8px;
      border-radius: 999px;
      background: rgba(18, 20, 24, 0.84);
      color: #ffffff;
      font-size: 11px;
      font-weight: 600;
      letter-spacing: 0.01em;
      pointer-events: none;
      box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3);
      white-space: nowrap;
      opacity: 0;
      transition: opacity 0.2s ease;
    }

    .layer-plate.mode-3d .plate-tag,
    .layer-plate.mode-2d.is-hovered .plate-tag {
      opacity: 1;
    }

    .plate-tag-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: var(--layer-accent, #4285f4);
    }

    .empty-stage-banner {
      position: absolute;
      inset: 0;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 10px;
      background: rgba(0, 0, 0, 0.42);
      color: #ffffff;
      font-size: 13px;
      backdrop-filter: blur(2px);
      z-index: 20;
    }

    /* Layer Stack Sidebar */
    .sidebar {
      display: flex;
      flex-direction: column;
      gap: 8px;
      padding: 12px;
      border-radius: 12px;
      background: var(
        --mesop-surface-container-low-color,
        rgba(128, 128, 128, 0.08)
      );
      border: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.3));
      max-height: 68vh;
      overflow-y: auto;
      box-sizing: border-box;
    }

    .sidebar-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding-bottom: 6px;
      border-bottom: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.25));
    }

    .sidebar-title {
      font-size: 13px;
      font-weight: 700;
    }

    .sidebar-hint {
      font-size: 11px;
      color: var(--mesop-on-surface-variant-color, #5f6368);
    }

    .layer-card {
      display: flex;
      flex-direction: column;
      gap: 8px;
      padding: 10px;
      border-radius: 10px;
      border: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.28));
      background: var(--mesop-surface-container-lowest-color, rgba(255, 255, 255, 0.04));
      transition: border-color 0.15s ease, background 0.15s ease,
        opacity 0.15s ease;
    }

    .layer-card.is-hovered {
      border-color: var(--layer-accent, #4285f4);
      background: var(
        --mesop-surface-container-high-color,
        rgba(128, 128, 128, 0.12)
      );
    }

    .layer-card.is-hidden {
      opacity: 0.56;
    }

    .layer-top {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 8px;
    }

    .layer-identity {
      display: flex;
      align-items: flex-start;
      gap: 8px;
      min-width: 0;
    }

    .layer-dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      margin-top: 4px;
      flex-shrink: 0;
      background: var(--layer-accent, #4285f4);
    }

    .layer-names {
      display: flex;
      flex-direction: column;
      min-width: 0;
    }

    .layer-label {
      font-size: 13px;
      font-weight: 600;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .layer-id {
      font-size: 11px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      color: var(--mesop-on-surface-variant-color, #5f6368);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .layer-controls {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      flex-shrink: 0;
    }

    .icon-btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 28px;
      height: 28px;
      border-radius: 6px;
      border: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.3));
      background: transparent;
      color: var(--mesop-on-surface-color, inherit);
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      padding: 0;
      transition: background 0.15s ease, color 0.15s ease,
        border-color 0.15s ease;
    }

    .icon-btn:hover {
      background: var(
        --mesop-surface-container-high-color,
        rgba(128, 128, 128, 0.16)
      );
    }

    .icon-btn[active] {
      background: var(--mesop-primary-color, #1976d2);
      color: var(--mesop-on-primary-color, #ffffff);
      border-color: var(--mesop-primary-color, #1976d2);
    }

    .badges-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 5px;
    }

    .badge {
      font-size: 10px;
      font-weight: 600;
      padding: 2px 7px;
      border-radius: 999px;
      background: var(
        --mesop-secondary-container-color,
        rgba(66, 133, 244, 0.16)
      );
      color: var(--mesop-on-secondary-container-color, inherit);
    }

    .opacity-row {
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 11px;
      color: var(--mesop-on-surface-variant-color, #5f6368);
    }

    .opacity-row input[type="range"] {
      flex: 1;
      accent-color: var(--layer-accent, #4285f4);
      cursor: pointer;
    }

    .export-row {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      padding-top: 2px;
    }

    .mini-export-btn {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 4px 8px;
      border-radius: 6px;
      border: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.35));
      background: transparent;
      color: var(--mesop-on-surface-color, inherit);
      font-size: 11px;
      font-weight: 500;
      cursor: pointer;
    }

    .mini-export-btn:hover {
      background: var(
        --mesop-surface-container-high-color,
        rgba(128, 128, 128, 0.16)
      );
      border-color: var(--layer-accent, #4285f4);
    }

    .mini-export-btn svg {
      width: 13px;
      height: 13px;
      fill: currentColor;
    }

    .status-box {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 10px;
      min-height: 260px;
      padding: 24px;
      border-radius: 12px;
      background: var(
        --mesop-surface-container-low-color,
        rgba(128, 128, 128, 0.08)
      );
      border: 1px solid
        var(--mesop-outline-variant-color, rgba(128, 128, 128, 0.3));
      text-align: center;
      font-size: 13px;
      color: var(--mesop-on-surface-variant-color, #5f6368);
    }

    .spinner {
      width: 28px;
      height: 28px;
      border: 3px solid rgba(128, 128, 128, 0.25);
      border-top-color: var(--mesop-primary-color, #1976d2);
      border-radius: 50%;
      animation: spin 0.8s linear infinite;
    }

    @keyframes spin {
      to {
        transform: rotate(360deg);
      }
    }

    .security-footer {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-size: 11px;
      color: var(--mesop-on-surface-variant-color, #5f6368);
      padding: 0 2px;
    }
  `;

  static properties = {
    svgUri: { type: String },
    compact: { type: Boolean },
    _loading: { state: true },
    _error: { state: true },
    _doc: { state: true },
    _viewMode: { state: true },
    _backdrop: { state: true },
    _spreadPx: { state: true },
    _tiltDeg: { state: true },
    _layerState: { state: true },
    _soloLayerId: { state: true },
    _hoveredLayerId: { state: true },
  };

  constructor() {
    super();
    this.svgUri = "";
    this.compact = false;
    this._loading = false;
    this._error = "";
    this._doc = null;
    this._viewMode = "2d"; // "2d" | "3d"
    this._backdrop = "checkerboard"; // "checkerboard" | "light" | "dark"
    this._spreadPx = 54;
    this._tiltDeg = 48;
    this._layerState = {}; // { [id]: { visible: boolean, opacity: number } }
    this._soloLayerId = "";
    this._hoveredLayerId = "";
    this._loadedUri = "";
    this._isolatedSrcdocCache = new Map();
  }

  updated(changedProps) {
    if (changedProps.has("svgUri") && this.svgUri && this.svgUri !== this._loadedUri) {
      this._fetchLayers(this.svgUri);
    }
  }

  async _fetchLayers(uri) {
    if (!uri) return;
    this._loadedUri = uri;
    this._loading = true;
    this._error = "";
    this._doc = null;
    this._soloLayerId = "";
    this._hoveredLayerId = "";
    this._isolatedSrcdocCache.clear();

    try {
      const resp = await fetch(
        `/api/svg-layers?gcs_uri=${encodeURIComponent(uri)}`,
        { credentials: "same-origin" }
      );
      if (!resp.ok) {
        let detail = `HTTP ${resp.status}`;
        try {
          const errJson = await resp.json();
          if (errJson?.error) detail = errJson.error;
        } catch {
          // ignore JSON parse failure
        }
        throw new Error(detail);
      }
      const data = await resp.json();
      const nextState = {};
      for (const layer of data.layers || []) {
        nextState[layer.id] = { visible: true, opacity: 1 };
      }
      this._doc = data;
      this._layerState = nextState;
    } catch (err) {
      this._error = `Could not inspect SVG layers: ${err?.message || err}`;
    } finally {
      this._loading = false;
    }
  }

  _accentForIndex(index) {
    return LAYER_ACCENTS[index % LAYER_ACCENTS.length];
  }

  _stemName() {
    const raw = (this.svgUri || "layered.svg").split("?")[0].split("/").pop() || "layered.svg";
    return raw.replace(/\.svg$/i, "") || "layered";
  }

  _buildDefsBlock(defIds) {
    if (!this._doc) return "";
    const parts = [];
    const seen = new Set();
    for (const id of defIds || []) {
      if (seen.has(id)) continue;
      seen.add(id);
      const markup = this._doc.defsById?.[id];
      if (markup) parts.push(markup);
    }
    for (const anon of this._doc.anonymousDefs || []) {
      parts.push(anon);
    }
    return parts.length ? `<defs>${parts.join("")}</defs>` : "";
  }

  _wrapSrcdoc(svgMarkup) {
    return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>
      html, body {
        margin: 0;
        padding: 0;
        width: 100%;
        height: 100%;
        overflow: hidden;
        background: transparent;
        display: flex;
        align-items: center;
        justify-content: center;
      }
      svg {
        width: 100%;
        height: 100%;
        max-width: 100%;
        max-height: 100%;
        display: block;
      }
    </style></head><body>${svgMarkup}</body></html>`;
  }

  _getIsolatedLayerSrcdoc(layer) {
    if (!this._doc) return "";
    if (this._isolatedSrcdocCache.has(layer.id)) {
      return this._isolatedSrcdocCache.get(layer.id);
    }
    const defsXml = this._buildDefsBlock(layer.referencedDefIds);
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${this._doc.viewBox}" preserveAspectRatio="xMidYMid meet">${defsXml}${layer.markup}</svg>`;
    const doc = this._wrapSrcdoc(svg);
    this._isolatedSrcdocCache.set(layer.id, doc);
    return doc;
  }

  _toggleVisible(layerId) {
    const cur = this._layerState[layerId] || { visible: true, opacity: 1 };
    this._soloLayerId = "";
    this._layerState = {
      ...this._layerState,
      [layerId]: { ...cur, visible: !cur.visible },
    };
  }

  _toggleSolo(layerId) {
    if (!this._doc) return;
    if (this._soloLayerId === layerId) {
      // Restore all layers visible
      const restored = {};
      for (const l of this._doc.layers) {
        const cur = this._layerState[l.id] || { visible: true, opacity: 1 };
        restored[l.id] = { ...cur, visible: true };
      }
      this._soloLayerId = "";
      this._layerState = restored;
      return;
    }
    const soloed = {};
    for (const l of this._doc.layers) {
      const cur = this._layerState[l.id] || { visible: true, opacity: 1 };
      soloed[l.id] = { ...cur, visible: l.id === layerId };
    }
    this._soloLayerId = layerId;
    this._layerState = soloed;
  }

  _setOpacity(layerId, value) {
    const cur = this._layerState[layerId] || { visible: true, opacity: 1 };
    this._layerState = {
      ...this._layerState,
      [layerId]: { ...cur, opacity: Math.max(0, Math.min(1, value)) },
    };
  }

  _resetAll() {
    if (!this._doc) return;
    const reset = {};
    for (const l of this._doc.layers) {
      reset[l.id] = { visible: true, opacity: 1 };
    }
    this._soloLayerId = "";
    this._hoveredLayerId = "";
    this._layerState = reset;
  }

  _triggerBlobDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  _exportLayerSvg(layer) {
    if (!this._doc) return;
    const defsXml = this._buildDefsBlock(layer.referencedDefIds);
    const svgText = `<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" viewBox="${this._doc.viewBox}" width="${Math.round(this._doc.width)}" height="${Math.round(this._doc.height)}">\n${defsXml}\n${layer.markup}\n</svg>\n`;
    const blob = new Blob([svgText], { type: "image/svg+xml;charset=utf-8" });
    this._triggerBlobDownload(blob, `${this._stemName()}_${layer.id}.svg`);
  }

  _exportLayerRaster(layer) {
    if (!this._doc || !layer.rasterSource) return;
    let sourceXml = "";
    if (layer.rasterSource === "inline") {
      sourceXml = layer.markup || "";
    } else if (layer.rasterSource.startsWith("def:")) {
      const defId = layer.rasterSource.slice(4);
      sourceXml = this._doc.defsById?.[defId] || "";
    }
    const match = sourceXml.match(DATA_URI_EXTRACT_RE);
    if (!match) return;
    const mimeType = `image/${match[2].toLowerCase() === "jpg" ? "jpeg" : match[2].toLowerCase()}`;
    const b64 = match[3].replace(/\s+/g, "");
    const binary = atob(b64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) {
      bytes[i] = binary.charCodeAt(i);
    }
    const ext = layer.rasterExt || (mimeType === "image/png" ? "png" : "jpg");
    const blob = new Blob([bytes], { type: mimeType });
    this._triggerBlobDownload(blob, `${this._stemName()}_${layer.id}.${ext}`);
  }

  _exportVisibleCompositeSvg() {
    if (!this._doc) return;
    const neededDefs = new Set();
    const visibleLayerXml = [];
    for (const layer of this._doc.layers || []) {
      const st = this._layerState[layer.id] || { visible: true, opacity: 1 };
      if (!st.visible) continue;
      for (const d of layer.referencedDefIds || []) neededDefs.add(d);
      if (st.opacity < 0.999) {
        visibleLayerXml.push(
          `<g opacity="${st.opacity.toFixed(3)}">${layer.markup}</g>`
        );
      } else {
        visibleLayerXml.push(layer.markup);
      }
    }
    const defsXml = this._buildDefsBlock([...neededDefs]);
    const svgText = `<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" viewBox="${this._doc.viewBox}" width="${Math.round(this._doc.width)}" height="${Math.round(this._doc.height)}">\n${defsXml}\n${visibleLayerXml.join("\n")}\n</svg>\n`;
    const blob = new Blob([svgText], { type: "image/svg+xml;charset=utf-8" });
    this._triggerBlobDownload(blob, `${this._stemName()}_visible.svg`);
  }

  _renderEyeIcon(visible) {
    if (visible) {
      return html`<svg viewBox="0 0 24 24">
        <path
          d="M12 4.5C7 4.5 2.73 7.61 1 12c1.73 4.39 6 7.5 11 7.5s9.27-3.11 11-7.5c-1.73-4.39-6-7.5-11-7.5zM12 17c-2.76 0-5-2.24-5-5s2.24-5 5-5 5 2.24 5 5-2.24 5-5 5zm0-8c-1.66 0-3 1.34-3 3s1.34 3 3 3 3-1.34 3-3-1.34-3-3-3z"
        />
      </svg>`;
    }
    return html`<svg viewBox="0 0 24 24">
      <path
        d="M12 7c2.76 0 5 2.24 5 5 0 .65-.13 1.26-.36 1.83l2.92 2.92c1.51-1.26 2.7-2.89 3.43-4.75-1.73-4.39-6-7.5-11-7.5-1.4 0-2.74.25-3.98.7l2.16 2.16C10.74 7.13 11.35 7 12 7zM2 4.27l2.28 2.28.46.46A11.804 11.804 0 0 0 1 12c1.73 4.39 6 7.5 11 7.5 1.55 0 3.03-.3 4.38-.84l.42.42L19.73 22 21 20.73 3.27 3 2 4.27zM7.53 9.8l1.55 1.55c-.05.21-.08.43-.08.65 0 1.66 1.34 3 3 3 .22 0 .44-.03.65-.08l1.55 1.55c-.67.33-1.41.53-2.2.53-2.76 0-5-2.24-5-5 0-.79.2-1.53.53-2.2zm4.31-.78 3.15 3.15.02-.16c0-1.66-1.34-3-3-3l-.17.01z"
      />
    </svg>`;
  }

  _renderDownloadIcon() {
    return html`<svg viewBox="0 0 24 24">
      <path d="M5 20h14v-2H5v2zM19 9h-4V3H9v6H5l7 7 7-7z" />
    </svg>`;
  }

  render() {
    if (!this.svgUri) {
      return html`<div class="status-box">No layered SVG asset selected.</div>`;
    }

    if (this._loading) {
      return html`
        <div class="status-box">
          <div class="spinner"></div>
          <div>Sanitizing and extracting SVG layers...</div>
        </div>
      `;
    }

    if (this._error) {
      return html`
        <div class="status-box">
          <div>${this._error}</div>
          <button
            class="tool-btn"
            @click=${() => {
              this._loadedUri = "";
              this._fetchLayers(this.svgUri);
            }}
          >
            Retry
          </button>
        </div>
      `;
    }

    if (!this._doc || !(this._doc.layers || []).length) {
      return html`<div class="status-box">No inspectable layers found in this SVG.</div>`;
    }

    const layers = this._doc.layers;
    const visibleLayers = layers.filter(
      (l) => (this._layerState[l.id]?.visible ?? true)
    );
    const aspectRatio = `${this._doc.width} / ${this._doc.height}`;
    const anyHiddenOrFaded = layers.some((l) => {
      const st = this._layerState[l.id];
      return st && (!st.visible || st.opacity < 0.999);
    });

    // Display sidebar in Photoshop/Figma top-to-bottom paint order
    const sidebarLayers = [...layers].reverse();

    return html`
      <div class="shell">
        <div class="toolbar">
          <div class="toolbar-group">
            <div class="segmented" role="group" aria-label="View mode">
              <button
                class="seg-btn"
                ?active=${this._viewMode === "2d"}
                @click=${() => {
                  this._viewMode = "2d";
                }}
              >
                <svg viewBox="0 0 24 24">
                  <path
                    d="M3 5v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2zm16 14H5V5h14v14z"
                  />
                </svg>
                2D Composite
              </button>
              <button
                class="seg-btn"
                ?active=${this._viewMode === "3d"}
                @click=${() => {
                  this._viewMode = "3d";
                }}
              >
                <svg viewBox="0 0 24 24">
                  <path
                    d="m11.99 18.54-7.37-5.73L3 14.07l9 7 9-7-1.63-1.27-7.38 5.74zM12 16l7.36-5.73L21 9l-9-7-9 7 1.63 1.27L12 16z"
                  />
                </svg>
                3D Exploded
              </button>
            </div>

            ${this._viewMode === "3d"
              ? html`
                  <label class="slider-inline">
                    Spread
                    <input
                      type="range"
                      min="24"
                      max="96"
                      .value=${String(this._spreadPx)}
                      @input=${(e) => {
                        this._spreadPx = Number(e.target.value);
                      }}
                    />
                  </label>
                  <label class="slider-inline">
                    Tilt
                    <input
                      type="range"
                      min="25"
                      max="65"
                      .value=${String(this._tiltDeg)}
                      @input=${(e) => {
                        this._tiltDeg = Number(e.target.value);
                      }}
                    />
                  </label>
                `
              : ""}
          </div>

          <div class="toolbar-group">
            <div class="segmented" role="group" aria-label="Backdrop">
              <button
                class="seg-btn"
                ?active=${this._backdrop === "checkerboard"}
                @click=${() => {
                  this._backdrop = "checkerboard";
                }}
              >
                Checker
              </button>
              <button
                class="seg-btn"
                ?active=${this._backdrop === "light"}
                @click=${() => {
                  this._backdrop = "light";
                }}
              >
                Light
              </button>
              <button
                class="seg-btn"
                ?active=${this._backdrop === "dark"}
                @click=${() => {
                  this._backdrop = "dark";
                }}
              >
                Dark
              </button>
            </div>

            <button
              class="tool-btn"
              ?disabled=${!anyHiddenOrFaded}
              @click=${() => this._resetAll()}
              title="Show all layers at 100% opacity"
            >
              Show All
            </button>
            <button
              class="tool-btn primary"
              ?disabled=${visibleLayers.length === 0}
              @click=${() => this._exportVisibleCompositeSvg()}
              title="Download SVG containing only visible layers with current opacities"
            >
              ${this._renderDownloadIcon()}
              Export Visible SVG
            </button>
          </div>
        </div>

        <div class="workspace ${this.compact ? "compact" : ""}">
          <div class="stage backdrop-${this._backdrop}">
            <div class="stage-viewport ${this._viewMode === "3d" ? "mode-3d" : ""}">
              <div
                class="layer-stack ${this._viewMode === "3d" ? "mode-3d" : ""}"
                style="aspect-ratio: ${aspectRatio}; ${this._viewMode === "3d"
                  ? `transform: rotateX(${this._tiltDeg}deg) rotateZ(-28deg);`
                  : "transform: none;"}"
              >
                ${layers.map((layer) => {
                  const st = this._layerState[layer.id] || {
                    visible: true,
                    opacity: 1,
                  };
                  const accent = this._accentForIndex(layer.index);
                  const isHovered = this._hoveredLayerId === layer.id;
                  const isDimmed = Boolean(this._hoveredLayerId) && !isHovered;
                  const visIdx = visibleLayers.findIndex(
                    (vl) => vl.id === layer.id
                  );
                  const centerOffset =
                    visIdx >= 0
                      ? (visIdx - (visibleLayers.length - 1) / 2) *
                        this._spreadPx
                      : 0;
                  const z = centerOffset + (isHovered ? 18 : 0);
                  const plateTransform =
                    this._viewMode === "3d"
                      ? `translateZ(${z}px)`
                      : "none";
                  return html`
                    <div
                      class="layer-plate ${this._viewMode === "3d"
                        ? "mode-3d"
                        : "mode-2d"} ${!st.visible ? "is-hidden" : ""} ${isHovered
                        ? "is-hovered"
                        : ""} ${isDimmed ? "is-dimmed" : ""}"
                      style="--layer-accent: ${accent}; opacity: ${st.visible
                        ? st.opacity
                        : 0}; transform: ${plateTransform};"
                      @mouseenter=${() => {
                        if (this._viewMode === "3d" && st.visible) {
                          this._hoveredLayerId = layer.id;
                        }
                      }}
                      @mouseleave=${() => {
                        if (this._viewMode === "3d") {
                          this._hoveredLayerId = "";
                        }
                      }}
                      @dblclick=${() => {
                        if (this._viewMode === "3d" && st.visible) {
                          this._toggleSolo(layer.id);
                        }
                      }}
                      title=${this._viewMode === "3d"
                        ? `Hover to spotlight · Double-click to Solo ${layer.label}`
                        : layer.label}
                    >
                      <iframe
                        class="plate-iframe"
                        sandbox=""
                        title="Layer ${layer.label}"
                        .srcdoc=${this._getIsolatedLayerSrcdoc(layer)}
                      ></iframe>
                      <div class="plate-tag">
                        <span class="plate-tag-dot"></span>
                        ${layer.label}
                      </div>
                    </div>
                  `;
                })}
              </div>
            </div>
            ${visibleLayers.length === 0
              ? html`
                  <div class="empty-stage-banner">
                    <div>All layers are hidden.</div>
                    <button
                      class="tool-btn primary"
                      @click=${() => this._resetAll()}
                    >
                      Show All Layers
                    </button>
                  </div>
                `
              : ""}
          </div>

          <div class="sidebar">
            <div class="sidebar-header">
              <span class="sidebar-title">Layers (${layers.length})</span>
              <span class="sidebar-hint">Top → Bottom</span>
            </div>

            ${sidebarLayers.map((layer) => {
              const st = this._layerState[layer.id] || {
                visible: true,
                opacity: 1,
              };
              const accent = this._accentForIndex(layer.index);
              const isSolo = this._soloLayerId === layer.id;
              const isHovered = this._hoveredLayerId === layer.id;
              return html`
                <div
                  class="layer-card ${isHovered ? "is-hovered" : ""} ${!st.visible
                    ? "is-hidden"
                    : ""}"
                  style="--layer-accent: ${accent};"
                  @mouseenter=${() => {
                    this._hoveredLayerId = layer.id;
                  }}
                  @mouseleave=${() => {
                    this._hoveredLayerId = "";
                  }}
                >
                  <div class="layer-top">
                    <div class="layer-identity">
                      <span class="layer-dot"></span>
                      <div class="layer-names">
                        <span class="layer-label">${layer.label}</span>
                        <span class="layer-id">#${layer.id}</span>
                      </div>
                    </div>
                    <div class="layer-controls">
                      <button
                        class="icon-btn"
                        ?active=${st.visible}
                        @click=${() => this._toggleVisible(layer.id)}
                        title=${st.visible ? "Hide layer" : "Show layer"}
                      >
                        ${this._renderEyeIcon(st.visible)}
                      </button>
                      <button
                        class="icon-btn"
                        ?active=${isSolo}
                        @click=${() => this._toggleSolo(layer.id)}
                        title=${isSolo ? "Exit solo (show all)" : "Solo this layer"}
                      >
                        S
                      </button>
                    </div>
                  </div>

                  <div class="badges-row">
                    ${(layer.badges || []).map(
                      (b) => html`<span class="badge">${b}</span>`
                    )}
                  </div>

                  <div class="opacity-row">
                    <span>Opacity</span>
                    <input
                      type="range"
                      min="0"
                      max="100"
                      ?disabled=${!st.visible}
                      .value=${String(Math.round(st.opacity * 100))}
                      @input=${(e) =>
                        this._setOpacity(
                          layer.id,
                          Number(e.target.value) / 100
                        )}
                    />
                    <span>${Math.round(st.opacity * 100)}%</span>
                  </div>

                  <div class="export-row">
                    <button
                      class="mini-export-btn"
                      @click=${() => this._exportLayerSvg(layer)}
                      title="Download isolated standalone SVG for ${layer.label}"
                    >
                      ${this._renderDownloadIcon()}
                      Layer SVG
                    </button>
                    ${layer.rasterSource
                      ? html`
                          <button
                            class="mini-export-btn"
                            @click=${() => this._exportLayerRaster(layer)}
                            title="Extract raw ${(layer.rasterExt || "png").toUpperCase()} cutout from ${layer.label}"
                          >
                            ${this._renderDownloadIcon()}
                            Extract ${(layer.rasterExt || "png").toUpperCase()}
                          </button>
                        `
                      : ""}
                  </div>
                </div>
              `;
            })}
          </div>
        </div>

        <div class="security-footer">
          <span>
            Canvas: <strong>${Math.round(this._doc.width)}×${Math.round(this._doc.height)}</strong> ·
            Visible: <strong>${visibleLayers.length}/${layers.length}</strong>
          </span>
          <span>
            Sanitized allowlist XML · Rendered in scriptless <code>sandbox=""</code> frames
          </span>
        </div>
      </div>
    `;
  }
}

if (!customElements.get("svg-layer-viewer")) {
  customElements.define("svg-layer-viewer", SvgLayerViewer);
}
