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

import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const sourcePath = path.join(__dirname, "mask_editor.js");
const source = fs.readFileSync(sourcePath, "utf8");

function loadMaskEditorClass() {
  const registered = new Map();
  const fakeCtx = {
    clearRect() {},
    drawImage() {},
    getImageData(_x, _y, w, h) {
      return { width: w, height: h, data: { byteLength: w * h * 4 } };
    },
    putImageData() {},
    createImageData(w, h) {
      return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) };
    },
    save() {},
    restore() {},
    beginPath() {},
    arc() {},
    fill() {},
    moveTo() {},
    lineTo() {},
    stroke() {},
  };

  const makeCanvas = () => ({
    width: 0,
    height: 0,
    getContext: () => fakeCtx,
    toDataURL: () => "data:image/png;base64,",
  });

  const globals = {
    document: { createElement: () => makeCanvas() },
    window: { addEventListener() {}, removeEventListener() {} },
    customElements: {
      get: (name) => registered.get(name),
      define: (name, cls) => registered.set(name, cls),
    },
    MesopEvent: class MesopEvent {
      constructor(type, detail) {
        this.type = type;
        this.detail = detail;
      }
    },
  };

  class LitElement {
    dispatchEvent() {}
  }
  const css = (strings, ...values) =>
    String.raw({ raw: strings }, ...values);
  const html = (strings, ...values) =>
    String.raw({ raw: strings }, ...values);

  const stripped = source.replace(/^import\s+.*?;\s*$/m, "");
  const factory = new Function(
    "LitElement",
    "css",
    "html",
    "document",
    "window",
    "customElements",
    "MesopEvent",
    `${stripped}\nreturn MaskEditor;`
  );

  return factory(
    LitElement,
    css,
    html,
    globals.document,
    globals.window,
    globals.customElements,
    globals.MesopEvent
  );
}

test("uses Mesop --sys-* theme tokens instead of undefined --mesop-*-color tokens", () => {
  const MaskEditor = loadMaskEditorClass();
  const styles = String(MaskEditor.styles);
  assert.doesNotMatch(
    styles,
    /--mesop-[a-z-]+-color/,
    "mask_editor.js should not reference undefined --mesop-*-color tokens"
  );
  for (const token of [
    "--sys-on-surface",
    "--sys-surface-container-low",
    "--sys-outline-variant",
    "--sys-surface-container-high",
    "--sys-primary",
    "--sys-on-primary",
    "--sys-on-surface-variant",
    "--sys-error",
  ]) {
    assert.ok(styles.includes(token), `expected styles to include ${token}`);
  }
});

test("caps undo history to 512 MiB for large images while preserving 25 steps for small images", () => {
  const MaskEditor = loadMaskEditorClass();
  const editor = new MaskEditor();

  // 8192 x 8192 RGBA = 256 MiB per snapshot -> at most 2 snapshots fit in 512 MiB
  editor._naturalWidth = 8192;
  editor._naturalHeight = 8192;
  for (let i = 0; i < 5; i++) {
    editor._pushUndoSnapshot();
  }
  assert.equal(editor._history.length, 2);
  assert.equal(editor._undoCount, 2);

  // Small image: 100 x 100 RGBA = 40 KiB -> capped at MAX_UNDO_STEPS (25)
  editor._history = [];
  editor._undoCount = 0;
  editor._naturalWidth = 100;
  editor._naturalHeight = 100;
  for (let i = 0; i < 30; i++) {
    editor._pushUndoSnapshot();
  }
  assert.equal(editor._history.length, 25);
  assert.equal(editor._undoCount, 25);
});

test("focuses overlay canvas on pointerdown so Ctrl/Cmd+Z undoes after a stroke", () => {
  const MaskEditor = loadMaskEditorClass();
  const editor = new MaskEditor();
  editor._naturalWidth = 64;
  editor._naturalHeight = 64;

  const rendered = String(editor.render());
  assert.match(
    rendered,
    /<canvas[^>]*class="overlay-canvas"[^>]*tabindex="0"/s,
    "overlay canvas must be focusable via tabindex='0'"
  );

  const shadowRoot = {
    activeElement: null,
    querySelector: () => overlayCanvas,
  };
  let focusCalledWith = null;
  const overlayCanvas = {
    width: 64,
    height: 64,
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 64, height: 64 }),
    getContext: () => editor._maskCanvas.getContext("2d"),
    setPointerCapture() {},
    focus(opts) {
      focusCalledWith = opts;
      shadowRoot.activeElement = overlayCanvas;
    },
  };
  editor.shadowRoot = shadowRoot;

  editor._onPointerDown({
    button: 0,
    pointerType: "mouse",
    pointerId: 1,
    clientX: 10,
    clientY: 10,
    currentTarget: overlayCanvas,
    preventDefault() {},
  });

  assert.deepEqual(focusCalledWith, { preventScroll: true });
  assert.equal(editor._undoCount, 1);

  let prevented = false;
  editor._handleKeyDown({
    ctrlKey: true,
    metaKey: false,
    shiftKey: false,
    key: "z",
    preventDefault() {
      prevented = true;
    },
  });

  assert.equal(prevented, true);
  assert.equal(editor._undoCount, 0);
});
