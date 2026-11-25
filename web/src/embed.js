/*
 * BookingStudio ·
 * web/src/embed.js
 *
 * Shows a BookingStudio booking page inside another website. Paste where it should appear:
 *
 *   <div data-bookingstudio="https://book.example.com/book/jane"></div>
 *   <script src="https://book.example.com/embed.js" async></script>
 *
 * The page is shown in a frame that grows to fit it, so there's no scroll bar inside a scroll
 * bar. Works with a person's page, one booking type, or /book for everyone.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */
(function () {
  'use strict';
  var frames = [];
  function mount(box) {
    if (box.getAttribute('data-bookingstudio-ready')) return;
    var address = box.getAttribute('data-bookingstudio');
    if (!address) return;
    var url = new URL(address, location.href);
    url.searchParams.set('embed', '1');
    var frame = document.createElement('iframe');
    frame.src = url.toString();
    frame.title = box.getAttribute('data-title') || 'Book an appointment';
    frame.loading = 'lazy';
    frame.style.cssText = 'width:100%;border:0;min-height:560px;display:block;color-scheme:normal';
    frame.setAttribute('allow', 'clipboard-write');
    box.appendChild(frame);
    box.setAttribute('data-bookingstudio-ready', '1');
    frames.push({ frame: frame, origin: url.origin });
  }
  window.addEventListener('message', function (event) {
    var data = event.data;
    if (!data || data.bookingstudio !== 'height') return;
    for (var i = 0; i < frames.length; i++) {
      if (frames[i].frame.contentWindow === event.source && frames[i].origin === event.origin) {
        frames[i].frame.style.height = Math.max(400, Math.ceil(data.height) + 4) + 'px';
      }
    }
  });
  function all() {
    var boxes = document.querySelectorAll('[data-bookingstudio]');
    for (var i = 0; i < boxes.length; i++) mount(boxes[i]);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', all);
  else all();
})();
