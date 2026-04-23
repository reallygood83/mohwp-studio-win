// save-hook.js — intercept the rhwp editor's File→Save to run Studio's
// postprocess over the exported HWP bytes before they hit disk.
//
// Flow:
//   1. rhwp editor calls wasm.exportHwp() → bytes
//   2. creates Blob, then either uses showSaveFilePicker (modern) or
//      an anchor element with download attribute (fallback)
//   3. we wrap both save exits so we can swap the bytes for a
//      flags-corrected version obtained from /api/postprocess-hwp on
//      the Studio origin.
//
// Studio runs on a different port (default 8000) than the rhwp editor
// (default 7700), so the parent page posts its origin to us after load.
// If we never receive one, we fall back to 127.0.0.1:8000 then give up.

(function () {
  'use strict';

  const HWP_MAGIC = [0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1];
  let studioOrigin = null;
  let resolveOrigin;
  const studioOriginReady = new Promise((resolve) => {
    resolveOrigin = resolve;
  });
  // Learn the parent (Studio) origin from its first postMessage to us.
  // Studio's app.js calls sendEditorRequest('ready') right after the iframe's
  // load event, so the origin is captured well before any user save action.
  window.addEventListener('message', (ev) => {
    if (studioOrigin) return;
    if (ev.origin && ev.origin !== window.location.origin && ev.origin !== 'null') {
      studioOrigin = ev.origin;
      resolveOrigin(studioOrigin);
    }
  });
  // Safety: 3 s fallback to default Studio port so we never hang the save UI.
  setTimeout(() => {
    if (!studioOrigin) {
      studioOrigin = 'http://127.0.0.1:8000';
      resolveOrigin(studioOrigin);
    }
  }, 3000);

  function isHwpBytes(bytes) {
    if (!bytes || bytes.length < HWP_MAGIC.length) return false;
    for (let i = 0; i < HWP_MAGIC.length; i++) {
      if (bytes[i] !== HWP_MAGIC[i]) return false;
    }
    return true;
  }

  async function toUint8(data) {
    if (data instanceof Uint8Array) return data;
    if (data instanceof ArrayBuffer) return new Uint8Array(data);
    if (ArrayBuffer.isView(data)) {
      return new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
    }
    if (data instanceof Blob) return new Uint8Array(await data.arrayBuffer());
    return null;
  }

  function bytesToBase64(bytes) {
    // Chunk to avoid argument-length limits on large HWPs.
    let out = '';
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      out += String.fromCharCode.apply(
        null,
        bytes.subarray(i, Math.min(i + chunk, bytes.length)),
      );
    }
    return btoa(out);
  }

  function base64ToBytes(b64) {
    const bin = atob(b64);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  async function postprocess(bytes) {
    const origin = await studioOriginReady;
    if (!origin) return bytes;
    try {
      const resp = await fetch(origin + '/api/postprocess-hwp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ base64: bytesToBase64(bytes) }),
      });
      if (!resp.ok) {
        console.warn('[mohwp save-hook] postprocess HTTP', resp.status);
        return bytes;
      }
      const data = await resp.json();
      if (!data || !data.ok || !data.data || !data.data.base64) {
        console.warn('[mohwp save-hook] postprocess response invalid', data);
        return bytes;
      }
      return base64ToBytes(data.data.base64);
    } catch (err) {
      console.warn('[mohwp save-hook] postprocess failed, using original', err);
      return bytes;
    }
  }

  // ---------- Modern: window.showSaveFilePicker -----------------------------
  if (typeof window.showSaveFilePicker === 'function') {
    const origPicker = window.showSaveFilePicker.bind(window);
    window.showSaveFilePicker = async function (opts) {
      const handle = await origPicker(opts);
      const isHwpIntent = opts?.types?.some((t) =>
        Object.keys(t?.accept || {}).some(
          (mime) => mime === 'application/x-hwp' || mime === 'application/haansofthwp',
        ) || (t?.accept && Object.values(t.accept).flat().some((ext) => /\.hwp$/i.test(ext))),
      );
      if (!isHwpIntent) return handle;

      const origCreateWritable = handle.createWritable.bind(handle);
      handle.createWritable = async function (...args) {
        const writable = await origCreateWritable(...args);
        const origWrite = writable.write.bind(writable);
        writable.write = async function (chunk) {
          // chunk may be {type,data,position,size} or raw data
          let data = chunk;
          if (chunk && typeof chunk === 'object' && 'data' in chunk) {
            data = chunk.data;
          }
          const bytes = await toUint8(data);
          if (bytes && isHwpBytes(bytes)) {
            const fixed = await postprocess(bytes);
            return origWrite(fixed);
          }
          return origWrite(chunk);
        };
        return writable;
      };
      return handle;
    };
    console.log('[mohwp save-hook] showSaveFilePicker wrapped');
  }

  // ---------- Fallback: <a download> blob URL click ------------------------
  const origClick = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    const download = this.download;
    const href = this.href;
    if (
      typeof download === 'string' &&
      /\.hwp$/i.test(download) &&
      typeof href === 'string' &&
      href.startsWith('blob:')
    ) {
      const anchor = this;
      (async () => {
        try {
          const resp = await fetch(href);
          const blob = await resp.blob();
          const bytes = new Uint8Array(await blob.arrayBuffer());
          if (!isHwpBytes(bytes)) {
            origClick.call(anchor);
            return;
          }
          const fixed = await postprocess(bytes);
          const newBlob = new Blob([fixed], { type: 'application/x-hwp' });
          const newUrl = URL.createObjectURL(newBlob);
          anchor.href = newUrl;
          origClick.call(anchor);
          setTimeout(() => URL.revokeObjectURL(newUrl), 5000);
        } catch (err) {
          console.warn('[mohwp save-hook] anchor intercept failed, falling through', err);
          origClick.call(anchor);
        }
      })();
      return;
    }
    return origClick.call(this);
  };
  console.log('[mohwp save-hook] anchor.click wrapped');
})();
