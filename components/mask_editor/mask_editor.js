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

const MASK_TINT_R = 255;
const MASK_TINT_G = 46;
const MASK_TINT_B = 122;
const MAX_UNDO_STEPS = 25;
const MAX_UNDO_BYTES = 512 * 1024 * 1024;

class MaskEditor extends LitElement {
  static styles = css`
    :host {
      display: block;
      width: 100%;
      box-sizing: border-box;
      color: var(--sys-on-surface, inherit);
      font-family: inherit;
    }

    .editor-shell {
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
      background: var(--sys-surface-container-low, rgba(128, 128, 128, 0.08));
      border: 1px solid var(--sys-outline-variant, rgba(128, 128, 128, 0.3));
    }

    .toolbar-group {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }

    .tool-btn {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 12px;
      border-radius: 8px;
      border: 1px solid var(--sys-outline-variant, rgba(128, 128, 128, 0.35));
      background: transparent;
      color: var(--sys-on-surface, inherit);
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.15s ease, border-color 0.15s ease;
    }

    .tool-btn:hover:not(:disabled) {
      background: var(--sys-surface-container-high, rgba(128, 128, 128, 0.16));
    }

    .tool-btn[active] {
      background: var(--sys-primary, #1976d2);
      color: var(--sys-on-primary, #ffffff);
      border-color: var(--sys-primary, #1976d2);
    }

    .tool-btn:disabled {
      opacity: 0.4;
      cursor: not-allowed;
    }

    .tool-btn svg {
      width: 16px;
      height: 16px;
      fill: currentColor;
      flex-shrink: 0;
    }

    .slider-control {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
      color: var(--sys-on-surface-variant, inherit);
      padding: 2px 6px;
    }

    .slider-control input[type="range"] {
      width: 96px;
      accent-color: var(--sys-primary, #1976d2);
      cursor: pointer;
    }

    .slider-value {
      min-width: 36px;
      text-align: right;
      font-variant-numeric: tabular-nums;
      font-weight: 600;
      color: var(--sys-on-surface, inherit);
    }

    .stage-wrapper {
      display: flex;
      align-items: center;
      justify-content: center;
      width: 100%;
      min-height: 360px;
      padding: 16px;
      box-sizing: border-box;
      border-radius: 12px;
      background: repeating-conic-gradient(
          rgba(128, 128, 128, 0.14) 0% 25%,
          rgba(128, 128, 128, 0.04) 0% 50%
        )
        50% / 20px 20px;
      border: 1px solid var(--sys-outline-variant, rgba(128, 128, 128, 0.3));
      overflow: hidden;
    }

    .canvas-stack {
      position: relative;
      display: inline-block;
      line-height: 0;
      max-width: 100%;
      border-radius: 6px;
      overflow: hidden;
      box-shadow: 0 2px 12px rgba(0, 0, 0, 0.18);
    }

    .base-image {
      display: block;
      max-width: 100%;
      max-height: 62vh;
      width: auto;
      height: auto;
      user-select: none;
      -webkit-user-drag: none;
      pointer-events: none;
    }

    .overlay-canvas {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      touch-action: none;
      cursor: none;
    }

    .overlay-canvas:focus:not(:focus-visible) {
      outline: none;
    }

    .brush-cursor {
      position: absolute;
      pointer-events: none;
      border-radius: 50%;
      transform: translate(-50%, -50%);
      border: 2px solid #ffffff;
      box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.75);
      box-sizing: border-box;
      z-index: 5;
    }

    .brush-cursor.brush-mode {
      background: rgba(255, 46, 122, 0.22);
    }

    .brush-cursor.eraser-mode {
      border-style: dashed;
      background: rgba(255, 255, 255, 0.12);
    }

    .status-bar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-size: 12px;
      color: var(--sys-on-surface-variant, #666);
      padding: 0 4px;
    }

    .legend-dot {
      display: inline-block;
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: rgba(255, 46, 122, 0.75);
      margin-right: 6px;
      vertical-align: middle;
    }

    .upload-error {
      color: var(--sys-error, #b00020);
      font-size: 12px;
      padding: 0 4px;
    }
  `;

  static get properties() {
    return {
      baseImageUrl: { type: String },
      initialMaskDataUrl: { type: String },
      resetToken: { type: Number },
      maskChangeEvent: { type: String },
      _tool: { state: true },
      _brushSize: { state: true },
      _overlayOpacity: { state: true },
      _naturalWidth: { state: true },
      _naturalHeight: { state: true },
      _hasMask: { state: true },
      _coveragePct: { state: true },
      _undoCount: { state: true },
      _cursorVisible: { state: true },
      _cursorX: { state: true },
      _cursorY: { state: true },
      _errorMsg: { state: true },
    };
  }

  constructor() {
    super();
    this.baseImageUrl = "";
    this.initialMaskDataUrl = "";
    this.resetToken = 0;
    this.maskChangeEvent = "";

    this._tool = "brush";
    this._brushSize = 44;
    this._overlayOpacity = 55;
    this._naturalWidth = 0;
    this._naturalHeight = 0;
    this._hasMask = false;
    this._coveragePct = 0;
    this._undoCount = 0;
    this._cursorVisible = false;
    this._cursorX = 0;
    this._cursorY = 0;
    this._errorMsg = "";

    this._maskCanvas = document.createElement("canvas");
    this._exportCanvas = document.createElement("canvas");
    this._history = [];
    this._isDrawing = false;
    this._lastPt = null;
    this._loadedBaseUrl = "";
    this._lastResetToken = 0;
    this._boundKeyDown = this._handleKeyDown.bind(this);
  }

  connectedCallback() {
    super.connectedCallback();
    window.addEventListener("keydown", this._boundKeyDown);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    window.removeEventListener("keydown", this._boundKeyDown);
  }

  updated(changedProps) {
    if (
      changedProps.has("resetToken") &&
      this.resetToken !== this._lastResetToken
    ) {
      this._lastResetToken = this.resetToken;
      if (this._naturalWidth > 0 && this._naturalHeight > 0) {
        this._resetMaskCanvas();
      }
    }
    if (
      changedProps.has("baseImageUrl") &&
      this.baseImageUrl !== this._loadedBaseUrl
    ) {
      this._errorMsg = "";
      if (!this.baseImageUrl) {
        this._loadedBaseUrl = "";
        this._naturalWidth = 0;
        this._naturalHeight = 0;
        this._history = [];
        this._undoCount = 0;
        this._hasMask = false;
        this._coveragePct = 0;
      }
    }
  }

  _handleKeyDown(e) {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z" && !e.shiftKey) {
      if (this._history.length > 0 && this.shadowRoot?.activeElement) {
        e.preventDefault();
        this._handleUndo();
      }
    }
  }

  _onImageLoad(e) {
    const img = e.target;
    const natW = img.naturalWidth || 0;
    const natH = img.naturalHeight || 0;
    if (!natW || !natH) return;

    const urlChanged = this.baseImageUrl !== this._loadedBaseUrl;
    const dimsChanged =
      natW !== this._naturalWidth || natH !== this._naturalHeight;

    if (!urlChanged && !dimsChanged) {
      this._syncOverlay();
      return;
    }

    this._loadedBaseUrl = this.baseImageUrl;
    this._naturalWidth = natW;
    this._naturalHeight = natH;
    this._maskCanvas.width = natW;
    this._maskCanvas.height = natH;
    this._exportCanvas.width = natW;
    this._exportCanvas.height = natH;
    this._history = [];
    this._undoCount = 0;

    const overlay = this.shadowRoot.querySelector(".overlay-canvas");
    if (overlay) {
      overlay.width = natW;
      overlay.height = natH;
    }

    const ctx = this._maskCanvas.getContext("2d", { willReadFrequently: true });
    ctx.clearRect(0, 0, natW, natH);

    if (this.initialMaskDataUrl) {
      this._hydrateMaskFromDataUrl(this.initialMaskDataUrl, false);
    } else {
      this._hasMask = false;
      this._coveragePct = 0;
      this._syncOverlay();
    }
  }

  _hydrateMaskFromDataUrl(dataUrl, shouldEmit) {
    const natW = this._naturalWidth;
    const natH = this._naturalHeight;
    if (!natW || !natH || !dataUrl) return;

    const img = new Image();
    img.onload = () => {
      const tmp = document.createElement("canvas");
      tmp.width = natW;
      tmp.height = natH;
      const tctx = tmp.getContext("2d", { willReadFrequently: true });
      tctx.imageSmoothingEnabled = false;
      tctx.clearRect(0, 0, natW, natH);
      tctx.drawImage(img, 0, 0, natW, natH);

      const src = tctx.getImageData(0, 0, natW, natH).data;
      const mctx = this._maskCanvas.getContext("2d", { willReadFrequently: true });
      const dstImg = mctx.createImageData(natW, natH);
      const dst = dstImg.data;

      let whiteCount = 0;
      for (let i = 0; i < src.length; i += 4) {
        const lum = 0.299 * src[i] + 0.587 * src[i + 1] + 0.114 * src[i + 2];
        if (src[i + 3] >= 128 && lum >= 128) {
          dst[i] = MASK_TINT_R;
          dst[i + 1] = MASK_TINT_G;
          dst[i + 2] = MASK_TINT_B;
          dst[i + 3] = 255;
          whiteCount++;
        }
      }

      // Fallback for alpha-only masks (e.g. black shapes on transparent background)
      if (whiteCount === 0) {
        let opaqueCount = 0;
        let transparentCount = 0;
        for (let i = 3; i < src.length; i += 4) {
          if (src[i] >= 128) opaqueCount++;
          else transparentCount++;
        }
        if (opaqueCount > 0 && transparentCount > 0) {
          for (let i = 0; i < src.length; i += 4) {
            if (src[i + 3] >= 128) {
              dst[i] = MASK_TINT_R;
              dst[i + 1] = MASK_TINT_G;
              dst[i + 2] = MASK_TINT_B;
              dst[i + 3] = 255;
              whiteCount++;
            }
          }
        }
      }

      mctx.putImageData(dstImg, 0, 0);
      this._syncOverlay();
      if (shouldEmit) {
        this._exportAndEmit();
      } else {
        const total = natW * natH;
        this._hasMask = whiteCount > 0;
        this._coveragePct = total > 0 ? Math.round((whiteCount / total) * 1000) / 10 : 0;
      }
    };
    img.onerror = () => {
      this._errorMsg = "Could not load the selected mask image.";
    };
    img.src = dataUrl;
  }

  _pushUndoSnapshot() {
    if (!this._naturalWidth || !this._naturalHeight) return;
    const mctx = this._maskCanvas.getContext("2d", { willReadFrequently: true });
    const snap = mctx.getImageData(0, 0, this._naturalWidth, this._naturalHeight);
    this._history.push(snap);
    const snapBytes =
      snap.data?.byteLength || this._naturalWidth * this._naturalHeight * 4;
    const maxStepsForBudget = Math.max(
      1,
      Math.floor(MAX_UNDO_BYTES / snapBytes)
    );
    const maxSteps = Math.min(MAX_UNDO_STEPS, maxStepsForBudget);
    while (this._history.length > maxSteps) {
      this._history.shift();
    }
    this._undoCount = this._history.length;
  }

  _syncOverlay() {
    const overlay = this.shadowRoot?.querySelector(".overlay-canvas");
    if (!overlay || !this._naturalWidth || !this._naturalHeight) return;
    if (overlay.width !== this._naturalWidth || overlay.height !== this._naturalHeight) {
      overlay.width = this._naturalWidth;
      overlay.height = this._naturalHeight;
    }
    const octx = overlay.getContext("2d");
    octx.clearRect(0, 0, overlay.width, overlay.height);
    octx.save();
    octx.globalAlpha = this._overlayOpacity / 100;
    octx.drawImage(this._maskCanvas, 0, 0);
    octx.restore();
  }

  _getCanvasCoords(e) {
    const overlay = this.shadowRoot.querySelector(".overlay-canvas");
    const rect = overlay.getBoundingClientRect();
    const scaleX = this._naturalWidth / (rect.width || 1);
    const scaleY = this._naturalHeight / (rect.height || 1);
    return {
      x: (e.clientX - rect.left) * scaleX,
      y: (e.clientY - rect.top) * scaleY,
      displayX: e.clientX - rect.left,
      displayY: e.clientY - rect.top,
      brushRadiusNat: (this._brushSize * ((scaleX + scaleY) / 2)) / 2,
    };
  }

  _drawSegment(fromPt, toPt, radiusNat) {
    const mctx = this._maskCanvas.getContext("2d", { willReadFrequently: true });
    mctx.save();
    mctx.lineCap = "round";
    mctx.lineJoin = "round";
    mctx.lineWidth = Math.max(2, radiusNat * 2);
    if (this._tool === "eraser") {
      mctx.globalCompositeOperation = "destination-out";
      mctx.strokeStyle = "rgba(0,0,0,1)";
      mctx.fillStyle = "rgba(0,0,0,1)";
    } else {
      mctx.globalCompositeOperation = "source-over";
      const tint = `rgb(${MASK_TINT_R}, ${MASK_TINT_G}, ${MASK_TINT_B})`;
      mctx.strokeStyle = tint;
      mctx.fillStyle = tint;
    }

    const dx = toPt.x - fromPt.x;
    const dy = toPt.y - fromPt.y;
    if (dx * dx + dy * dy < 0.25) {
      mctx.beginPath();
      mctx.arc(toPt.x, toPt.y, Math.max(1, radiusNat), 0, Math.PI * 2);
      mctx.fill();
    } else {
      mctx.beginPath();
      mctx.moveTo(fromPt.x, fromPt.y);
      mctx.lineTo(toPt.x, toPt.y);
      mctx.stroke();
    }
    mctx.restore();
  }

  _onPointerDown(e) {
    if (!this._naturalWidth || !this._naturalHeight) return;
    if (e.button !== 0 && e.pointerType === "mouse") return;
    e.preventDefault();
    this._errorMsg = "";
    e.currentTarget.focus?.({ preventScroll: true });
    e.currentTarget.setPointerCapture(e.pointerId);
    this._pushUndoSnapshot();
    this._isDrawing = true;
    const pt = this._getCanvasCoords(e);
    this._cursorX = pt.displayX;
    this._cursorY = pt.displayY;
    this._cursorVisible = true;
    this._lastPt = pt;
    this._drawSegment(pt, pt, pt.brushRadiusNat);
    this._syncOverlay();
  }

  _onPointerMove(e) {
    if (!this._naturalWidth || !this._naturalHeight) return;
    const pt = this._getCanvasCoords(e);
    this._cursorX = pt.displayX;
    this._cursorY = pt.displayY;
    this._cursorVisible = true;
    if (!this._isDrawing || !this._lastPt) return;
    e.preventDefault();
    this._drawSegment(this._lastPt, pt, pt.brushRadiusNat);
    this._lastPt = pt;
    this._syncOverlay();
  }

  _onPointerUp(e) {
    if (!this._isDrawing) return;
    this._isDrawing = false;
    this._lastPt = null;
    try {
      e.currentTarget.releasePointerCapture(e.pointerId);
    } catch (_) {
      // Ignore if pointer capture already ended
    }
    this._exportAndEmit();
  }

  _onPointerLeave() {
    this._cursorVisible = false;
  }

  _handleInvert() {
    if (!this._naturalWidth || !this._naturalHeight) return;
    this._errorMsg = "";
    this._pushUndoSnapshot();
    const mctx = this._maskCanvas.getContext("2d", { willReadFrequently: true });
    const imgData = mctx.getImageData(0, 0, this._naturalWidth, this._naturalHeight);
    const data = imgData.data;
    for (let i = 0; i < data.length; i += 4) {
      if (data[i + 3] >= 128) {
        data[i] = 0;
        data[i + 1] = 0;
        data[i + 2] = 0;
        data[i + 3] = 0;
      } else {
        data[i] = MASK_TINT_R;
        data[i + 1] = MASK_TINT_G;
        data[i + 2] = MASK_TINT_B;
        data[i + 3] = 255;
      }
    }
    mctx.putImageData(imgData, 0, 0);
    this._syncOverlay();
    this._exportAndEmit();
  }

  _handleUndo() {
    if (this._history.length === 0) return;
    this._errorMsg = "";
    const snap = this._history.pop();
    this._undoCount = this._history.length;
    const mctx = this._maskCanvas.getContext("2d", { willReadFrequently: true });
    mctx.putImageData(snap, 0, 0);
    this._syncOverlay();
    this._exportAndEmit();
  }

  _handleClear() {
    if (!this._naturalWidth || !this._naturalHeight) return;
    this._errorMsg = "";
    this._pushUndoSnapshot();
    const mctx = this._maskCanvas.getContext("2d", { willReadFrequently: true });
    mctx.clearRect(0, 0, this._naturalWidth, this._naturalHeight);
    this._syncOverlay();
    this._exportAndEmit();
  }

  _resetMaskCanvas() {
    const mctx = this._maskCanvas.getContext("2d", { willReadFrequently: true });
    mctx.clearRect(0, 0, this._naturalWidth, this._naturalHeight);
    this._history = [];
    this._undoCount = 0;
    this._hasMask = false;
    this._coveragePct = 0;
    this._syncOverlay();
  }

  _triggerUploadMask() {
    const input = this.shadowRoot?.querySelector("#mask-file-input");
    if (input) {
      input.value = "";
      input.click();
    }
  }

  _handleFileUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    this._errorMsg = "";
    if (!file.type.startsWith("image/")) {
      this._errorMsg = "Please choose a PNG mask image.";
      return;
    }
    this._pushUndoSnapshot();
    const reader = new FileReader();
    reader.onload = () => {
      this._hydrateMaskFromDataUrl(String(reader.result || ""), true);
    };
    reader.onerror = () => {
      this._errorMsg = "Failed to read the selected file.";
    };
    reader.readAsDataURL(file);
  }

  _exportAndEmit() {
    const w = this._naturalWidth;
    const h = this._naturalHeight;
    if (!w || !h) return;

    const mctx = this._maskCanvas.getContext("2d", { willReadFrequently: true });
    const src = mctx.getImageData(0, 0, w, h).data;

    const ectx = this._exportCanvas.getContext("2d");
    const outImg = ectx.createImageData(w, h);
    const out = outImg.data;

    let whitePixels = 0;
    for (let i = 0; i < src.length; i += 4) {
      const isEdit = src[i + 3] >= 128;
      const v = isEdit ? 255 : 0;
      if (isEdit) whitePixels++;
      out[i] = v;
      out[i + 1] = v;
      out[i + 2] = v;
      out[i + 3] = 255;
    }

    const total = w * h;
    const hasMask = whitePixels > 0;
    const coveragePct = total > 0 ? Math.round((whitePixels / total) * 1000) / 10 : 0;
    this._hasMask = hasMask;
    this._coveragePct = coveragePct;

    let dataUrl = "";
    if (hasMask) {
      ectx.putImageData(outImg, 0, 0);
      dataUrl = this._exportCanvas.toDataURL("image/png");
    }

    if (this.maskChangeEvent) {
      this.dispatchEvent(
        new MesopEvent(this.maskChangeEvent, {
          dataUrl,
          width: w,
          height: h,
          hasMask,
          coveragePct,
        })
      );
    }
  }

  render() {
    const cursorClass = `brush-cursor ${
      this._tool === "eraser" ? "eraser-mode" : "brush-mode"
    }`;
    const cursorStyle = `left:${this._cursorX}px; top:${this._cursorY}px; width:${this._brushSize}px; height:${this._brushSize}px;`;

    return html`
      <div class="editor-shell">
        <div class="toolbar">
          <div class="toolbar-group">
            <button
              class="tool-btn"
              ?active=${this._tool === "brush"}
              @click=${() => {
                this._tool = "brush";
              }}
              title="Paint edit region (white in mask)"
            >
              <svg viewBox="0 0 24 24"><path d="M7 14c-1.66 0-3 1.34-3 3 0 1.31-1.16 2-2 2 .92 1.22 2.49 2 4 2 2.21 0 4-1.79 4-4 0-1.66-1.34-3-3-3zm13.71-9.37-1.34-1.34a.996.996 0 0 0-1.41 0L9 12.25 11.75 15l8.96-8.96a.996.996 0 0 0 0-1.41z"/></svg>
              Brush
            </button>
            <button
              class="tool-btn"
              ?active=${this._tool === "eraser"}
              @click=${() => {
                this._tool = "eraser";
              }}
              title="Erase mask region (black / keep)"
            >
              <svg viewBox="0 0 24 24"><path d="M16.24 3.56 21.19 8.5c.78.78.78 2.05 0 2.83L12.7 19.83c-.39.39-.9.58-1.41.58H7.12c-.53 0-1.04-.21-1.41-.59l-2.9-2.9a2 2 0 0 1 0-2.83L13.41 3.56c.78-.78 2.05-.78 2.83 0zM4.22 15.5l2.9 2.9h4.17l1.95-1.95-5.66-5.66-3.36 3.36c-.39.39-.39 1.02 0 1.35z"/></svg>
              Eraser
            </button>

            <label class="slider-control">
              Size
              <input
                type="range"
                min="6"
                max="160"
                .value=${String(this._brushSize)}
                @input=${(e) => {
                  this._brushSize = Number(e.target.value);
                }}
              />
              <span class="slider-value">${this._brushSize}px</span>
            </label>

            <label class="slider-control">
              Overlay
              <input
                type="range"
                min="20"
                max="90"
                .value=${String(this._overlayOpacity)}
                @input=${(e) => {
                  this._overlayOpacity = Number(e.target.value);
                  this._syncOverlay();
                }}
              />
              <span class="slider-value">${this._overlayOpacity}%</span>
            </label>
          </div>

          <div class="toolbar-group">
            <button
              class="tool-btn"
              @click=${this._handleInvert}
              ?disabled=${!this._naturalWidth}
              title="Invert edit/keep mask"
            >
              <svg viewBox="0 0 24 24"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm0 18V4c4.41 0 8 3.59 8 8s-3.59 8-8 8z"/></svg>
              Invert
            </button>
            <button
              class="tool-btn"
              @click=${this._handleUndo}
              ?disabled=${this._undoCount === 0}
              title="Undo last stroke (Ctrl/Cmd+Z)"
            >
              <svg viewBox="0 0 24 24"><path d="M12.5 8c-2.65 0-5.05.99-6.9 2.6L2 7v9h9l-3.62-3.62c1.39-1.16 3.16-1.88 5.12-1.88 3.54 0 6.55 2.31 7.6 5.5l2.37-.78C21.08 11.03 17.15 8 12.5 8z"/></svg>
              Undo
            </button>
            <button
              class="tool-btn"
              @click=${this._handleClear}
              ?disabled=${!this._hasMask}
              title="Clear mask"
            >
              <svg viewBox="0 0 24 24"><path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z"/></svg>
              Clear
            </button>
            <button
              class="tool-btn"
              @click=${this._triggerUploadMask}
              ?disabled=${!this._naturalWidth}
              title="Upload an existing binary PNG mask"
            >
              <svg viewBox="0 0 24 24"><path d="M9 16h6v-6h4l-7-7-7 7h4zm-4 2h14v2H5z"/></svg>
              Upload PNG
            </button>
            <input
              id="mask-file-input"
              type="file"
              accept="image/png,image/*"
              style="display:none"
              @change=${this._handleFileUpload}
            />
          </div>
        </div>

        ${this._errorMsg
          ? html`<div class="upload-error">${this._errorMsg}</div>`
          : ""}

        <div class="stage-wrapper">
          <div class="canvas-stack">
            <img
              class="base-image"
              .src=${this.baseImageUrl}
              draggable="false"
              @load=${this._onImageLoad}
            />
            <canvas
              class="overlay-canvas"
              tabindex="0"
              @pointerdown=${this._onPointerDown}
              @pointermove=${this._onPointerMove}
              @pointerup=${this._onPointerUp}
              @pointercancel=${this._onPointerUp}
              @pointerleave=${this._onPointerLeave}
            ></canvas>
            ${this._cursorVisible
              ? html`<div class=${cursorClass} style=${cursorStyle}></div>`
              : ""}
          </div>
        </div>

        <div class="status-bar">
          <div>
            <span class="legend-dot"></span>
            Painted region = <strong>edit (white)</strong> · Unpainted = <strong>keep (black)</strong>
          </div>
          <div>
            ${this._naturalWidth > 0
              ? html`Base: <strong>${this._naturalWidth}×${this._naturalHeight}</strong> · Selected: <strong>${this._coveragePct}%</strong>`
              : html`Loading base image...`}
          </div>
        </div>
      </div>
    `;
  }
}

if (!customElements.get("mask-editor")) {
  customElements.define("mask-editor", MaskEditor);
}
