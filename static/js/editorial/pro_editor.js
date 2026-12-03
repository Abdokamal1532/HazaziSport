/* Hazazi Sport — Pro Editorial JS:
   1) 10-item Searchable Infinite-Scroll Async Pickers (League, Team, Match, Player, Media)
   2) Multi-Block Article Builder (+ Paragraph, + Heading, + Image, + Quote, + Embed)
   3) Multi-Image Drag-and-Drop WebP Gallery
   4) Animated Cover Dropzones, Quick Duration Chips & Live SEO/Reading-Time Sync */

(() => {
  function getCsrfToken() {
    const inp = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return inp ? inp.value : "";
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /* ── 1. Searchable Infinite-Scroll Async Pickers (Strictly 10 items per page) ── */
  function initAsyncPickers() {
    const pickers = document.querySelectorAll("[data-async-picker]");
    if (!pickers.length) return;

    function closeAll(except) {
      pickers.forEach((p) => {
        if (p !== except) {
          p.classList.remove("open");
          const card = p.closest(".ed-card");
          if (card) card.classList.remove("ed-card-elevated");
        }
      });
    }

    document.addEventListener("click", (e) => {
      if (!e.target.closest("[data-async-picker]")) closeAll(null);
    });

    pickers.forEach((picker) => {
      const kind = picker.dataset.kind;
      const urlBase = picker.dataset.url;
      const inputId = picker.dataset.inputId;
      const placeholder = picker.dataset.placeholder || "اختر أو ابحث...";
      const isMulti = picker.dataset.multi === "1";
      const hiddenInput = document.getElementById(inputId);
      const trigger = picker.querySelector(".ed-picker-trigger");
      const valueEl = picker.querySelector(".ed-picker-value");
      const searchInput = picker.querySelector(".ed-picker-search");
      const listEl = picker.querySelector(".ed-picker-list");

      let page = 1;
      let hasMore = true;
      let loading = false;
      let loadedOnce = false;
      let currentQuery = "";
      let debounceTimer = null;
      let selectedItems = [];

      if (isMulti) {
        try {
          const parsed = JSON.parse(picker.dataset.initialItems || "[]");
          if (Array.isArray(parsed)) {
            selectedItems = parsed.filter((x) => x && x.id != null).map((x) => ({ id: String(x.id), label: String(x.label || "") }));
          }
        } catch (_e) {
          selectedItems = [];
        }
      }

      function syncMultiInput() {
        if (hiddenInput) hiddenInput.value = selectedItems.map((x) => x.id).join(",");
      }

      function renderChips() {
        if (isMulti) {
          syncMultiInput();
          if (!selectedItems.length) {
            valueEl.innerHTML = `<span class="ed-picker-placeholder">${escapeHtml(placeholder)}</span>`;
            return;
          }
          valueEl.innerHTML = selectedItems
            .map((it) => `<span class="ed-picker-chip" data-chip-id="${escapeHtml(it.id)}"><span>${escapeHtml(it.label)}</span><button type="button" class="ed-picker-clear" data-remove-id="${escapeHtml(it.id)}" title="إزالة">×</button></span>`)
            .join("");
          valueEl.querySelectorAll(".ed-picker-clear").forEach((btn) => {
            btn.addEventListener("click", (ev) => {
              ev.stopPropagation();
              const remId = btn.dataset.removeId;
              selectedItems = selectedItems.filter((x) => x.id !== remId);
              renderChips();
              listEl.querySelectorAll(`.ed-picker-option[data-opt-id="${remId}"]`).forEach((o) => o.classList.remove("selected"));
              picker.dispatchEvent(new CustomEvent("picker:change", { detail: { items: selectedItems } }));
            });
          });
          return;
        }
        const label = picker._singleLabel || "";
        if (label) {
          valueEl.innerHTML = `<span class="ed-picker-chip"><span>${escapeHtml(label)}</span><button type="button" class="ed-picker-clear" title="إزالة">×</button></span>`;
          valueEl.querySelector(".ed-picker-clear").addEventListener("click", (ev) => {
            ev.stopPropagation();
            if (hiddenInput) hiddenInput.value = "";
            picker._singleLabel = "";
            renderChips();
            picker.dispatchEvent(new CustomEvent("picker:change", { detail: { id: "", label: "", thumb: "" } }));
          });
        } else {
          valueEl.innerHTML = `<span class="ed-picker-placeholder">${escapeHtml(placeholder)}</span>`;
        }
      }

      picker._singleLabel = picker.dataset.initialLabel || "";
      renderChips();

      async function fetchPage(reset) {
        if (loading) return;
        if (reset) {
          page = 1;
          hasMore = true;
          listEl.innerHTML = `<div class="ed-picker-status"><span class="ed-spinner"></span> جاري البحث...</div>`;
        } else {
          if (!hasMore) return;
          const loader = document.createElement("div");
          loader.className = "ed-picker-status ed-more-loader";
          loader.innerHTML = `<span class="ed-spinner"></span> جاري تحميل 10 عناصر إضافية...`;
          listEl.appendChild(loader);
        }

        loading = true;
        try {
          const qs = new URLSearchParams({ q: currentQuery, page: String(page) });
          const res = await fetch(`${urlBase}?${qs.toString()}`, { headers: { "X-Requested-With": "XMLHttpRequest" } });
          const data = await res.json();
          if (reset) listEl.innerHTML = "";
          listEl.querySelectorAll(".ed-more-loader").forEach((n) => n.remove());

          const items = data.items || [];
          hasMore = Boolean(data.has_more);
          if (!items.length && page === 1) {
            listEl.innerHTML = `<div class="ed-picker-status">لا توجد نتائج مطابقة</div>`;
          } else {
            const currentVal = hiddenInput ? String(hiddenInput.value) : "";
            const selectedSet = new Set(selectedItems.map((x) => x.id));
            items.forEach((item) => {
              const idStr = String(item.id);
              const isSelected = isMulti ? selectedSet.has(idStr) : idStr === currentVal;
              const btn = document.createElement("button");
              btn.type = "button";
              btn.dataset.optId = idStr;
              btn.className = "ed-picker-option" + (isSelected ? " selected" : "");
              const visual = item.thumb
                ? `<img src="${escapeHtml(item.thumb)}" class="ed-picker-thumb" alt="">`
                : `<span>${escapeHtml(item.icon || "•")}</span>`;
              btn.innerHTML = `${visual}<span class="ed-picker-opt-text"><span class="ed-picker-opt-label">${escapeHtml(item.label)}</span><span class="ed-picker-opt-sub">${escapeHtml(item.sub || "")}</span></span>`;
              btn.addEventListener("click", (ev) => {
                ev.stopPropagation();
                if (isMulti) {
                  const idx = selectedItems.findIndex((x) => x.id === idStr);
                  if (idx >= 0) {
                    selectedItems.splice(idx, 1);
                    btn.classList.remove("selected");
                  } else {
                    selectedItems.push({ id: idStr, label: item.label });
                    btn.classList.add("selected");
                  }
                  renderChips();
                  picker.dispatchEvent(new CustomEvent("picker:change", { detail: { items: selectedItems } }));
                } else {
                  if (hiddenInput) hiddenInput.value = item.id;
                  picker._singleLabel = item.label;
                  renderChips();
                  picker.classList.remove("open");
                  const card = picker.closest(".ed-card");
                  if (card) card.classList.remove("ed-card-elevated");
                  picker.dispatchEvent(new CustomEvent("picker:change", { detail: item }));
                }
              });
              listEl.appendChild(btn);
            });
            if (hasMore) {
              const hint = document.createElement("div");
              hint.className = "ed-picker-status ed-more-loader";
              hint.textContent = "↓ مرّر للأسفل لتحميل المزيد";
              listEl.appendChild(hint);
            }
          }
          page += 1;
          loadedOnce = true;
        } catch (_err) {
          if (reset) listEl.innerHTML = `<div class="ed-picker-status">تعذر التحميل، حاول مجدداً</div>`;
        } finally {
          loading = false;
        }
      }

      trigger.addEventListener("click", () => {
        const willOpen = !picker.classList.contains("open");
        closeAll(picker);
        picker.classList.toggle("open", willOpen);
        const card = picker.closest(".ed-card");
        if (card) card.classList.toggle("ed-card-elevated", willOpen);
        if (willOpen) {
          if (!loadedOnce) fetchPage(true);
          setTimeout(() => searchInput && searchInput.focus(), 40);
        }
      });

      searchInput.addEventListener("input", () => {
        currentQuery = searchInput.value.trim();
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(() => fetchPage(true), 220);
      });

      listEl.addEventListener("scroll", () => {
        if (!hasMore || loading) return;
        if (listEl.scrollTop + listEl.clientHeight >= listEl.scrollHeight - 36) {
          fetchPage(false);
        }
      });

      // Live cover preview when selecting from media library
      if (kind === "media" && inputId === "id_cover_media") {
        picker.addEventListener("picker:change", (ev) => {
          const previewBox = document.getElementById("cover-dropzone-preview");
          const previewImg = document.getElementById("cover-dropzone-img");
          if (ev.detail.thumb && previewBox && previewImg) {
            previewImg.src = ev.detail.thumb;
            previewBox.classList.add("has-img");
          }
        });
      }
    });
  }

  /* ── Helper: Inline WebP Image Upload ── */
  async function uploadInlineImages(files, uploadUrl) {
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    const res = await fetch(uploadUrl, {
      method: "POST",
      headers: { "X-CSRFToken": getCsrfToken(), "X-Requested-With": "XMLHttpRequest" },
      body: fd,
    });
    const data = await res.json();
    return data.ok ? data.items || [] : [];
  }

  /* ── 2. Multi-Block Article Builder ── */
  function initBlockBuilder() {
    const root = document.querySelector("[data-block-builder]");
    if (!root) return;

    const listEl = root.querySelector(".ed-blocks-list");
    const blocksInput = document.getElementById("id_blocks_json");
    const bodyInput = document.getElementById("id_body");
    const uploadUrl = root.dataset.uploadUrl;
    const wordsEl = document.getElementById("ed-word-count");
    const readEl = document.getElementById("ed-read-time");

    let blocks = [];
    try {
      blocks = JSON.parse(root.dataset.initialBlocks || "[]");
    } catch (_e) {
      blocks = [];
    }
    if (!blocks.length) blocks = [{ type: "paragraph", text: "" }];

    const META = {
      paragraph: { icon: "📝", label: "فقرة نصية" },
      heading: { icon: "🏷️", label: "عنوان فرعي (H2)" },
      image: { icon: "🖼️", label: "صورة داخل الخبر" },
      quote: { icon: "❝", label: "اقتباس مميز" },
      embed: { icon: "▶", label: "فيديو يوتيوب / تغريدة X" },
    };

    function syncHidden() {
      const cleaned = blocks.filter((b) => b && typeof b === "object");
      if (blocksInput) blocksInput.value = JSON.stringify(cleaned);
      const compiled = cleaned
        .map((b) => {
          if (b.type === "heading" && b.text) return `## ${b.text}`;
          if (b.type === "quote" && b.text) return `> ${b.text}`;
          if (b.type === "image" && b.url) return `![${b.caption || ""}](${b.url})`;
          if (b.type === "embed" && b.url) return b.url;
          return b.text || "";
        })
        .filter((t) => t.trim().length > 0)
        .join("\n\n");
      if (bodyInput) bodyInput.value = compiled;

      const words = compiled.trim() ? compiled.trim().split(/\s+/).length : 0;
      if (wordsEl) wordsEl.textContent = `${words} كلمة`;
      if (readEl) readEl.textContent = `${Math.max(1, Math.ceil(words / 180))} د قراءة`;
    }

    function render() {
      listEl.innerHTML = "";
      blocks.forEach((blk, idx) => {
        const meta = META[blk.type] || META.paragraph;
        const card = document.createElement("div");
        card.className = "ed-block-card";
        card.dataset.type = blk.type;

        let innerHtml = "";
        if (blk.type === "heading") {
          innerHtml = `<input type="text" class="ed-block-heading-input" placeholder="اكتب عنواناً فرعياً واضحاً..." value="${escapeHtml(blk.text)}">`;
        } else if (blk.type === "quote") {
          innerHtml = `<textarea class="ed-block-textarea" rows="2" placeholder="اكتب نص الاقتباس أو التصريح...">${escapeHtml(blk.text)}</textarea>
            <input type="text" class="input" style="margin-top:6px;font-size:12px" data-field="author" placeholder="قائل التصريح (اختياري)..." value="${escapeHtml(blk.author || "")}">`;
        } else if (blk.type === "embed") {
          innerHtml = `<input type="url" class="input num" dir="ltr" placeholder="https://www.youtube.com/watch?v=... أو رابط تغريدة X" value="${escapeHtml(blk.url || "")}">`;
        } else if (blk.type === "image") {
          const hasUrl = Boolean(blk.url);
          innerHtml = `
            <div class="ed-dropzone" data-inline-img>
              <input type="file" accept="image/*" class="ed-file-hidden">
              <div class="ed-dropzone-preview ${hasUrl ? "has-img" : ""}">
                <img src="${escapeHtml(blk.url || "")}" alt="">
                <span class="ed-dropzone-badge">اضغط لتغيير الصورة</span>
              </div>
              <div class="ed-dropzone-empty" style="${hasUrl ? "display:none" : ""}">
                <span class="ed-dropzone-icon">📸</span>
                <div class="ed-dropzone-title">اسحب صورة هنا أو اضغط للرفع (تحويل WebP تلقائي)</div>
              </div>
            </div>
            <input type="text" class="input" style="margin-top:8px;font-size:12px" data-field="caption" placeholder="تعليق أسفل الصورة (اختياري)..." value="${escapeHtml(blk.caption || "")}">`;
        } else {
          innerHtml = `<textarea class="ed-block-textarea" rows="3" placeholder="اكتب نص الفقرة هنا...">${escapeHtml(blk.text)}</textarea>`;
        }

        card.innerHTML = `
          <div class="ed-block-head">
            <span class="ed-block-tag">${meta.icon} ${meta.label} #${idx + 1}</span>
            <div class="ed-block-actions">
              <button type="button" class="ed-icon-btn" data-move="-1" title="تحريك لأعلى">↑</button>
              <button type="button" class="ed-icon-btn" data-move="1" title="تحريك لأسفل">↓</button>
              <button type="button" class="ed-icon-btn danger" data-remove title="حذف الكتلة">✕</button>
            </div>
          </div>
          ${innerHtml}`;

        // Bind field updates
        const mainInput = card.querySelector(".ed-block-textarea, .ed-block-heading-input, input[type='url']");
        if (mainInput) {
          mainInput.addEventListener("input", () => {
            if (blk.type === "embed") blk.url = mainInput.value;
            else blk.text = mainInput.value;
            syncHidden();
          });
        }
        card.querySelectorAll("[data-field]").forEach((inp) => {
          inp.addEventListener("input", () => {
            blk[inp.dataset.field] = inp.value;
            syncHidden();
          });
        });

        // Inline image upload inside image block
        const imgZone = card.querySelector("[data-inline-img]");
        if (imgZone) {
          const fInp = imgZone.querySelector("input[type='file']");
          imgZone.addEventListener("click", () => fInp.click());
          imgZone.addEventListener("dragover", (e) => { e.preventDefault(); imgZone.classList.add("dragover"); });
          imgZone.addEventListener("dragleave", () => imgZone.classList.remove("dragover"));
          const handleFiles = async (files) => {
            if (!files || !files.length) return;
            imgZone.style.opacity = "0.6";
            const items = await uploadInlineImages([files[0]], uploadUrl);
            imgZone.style.opacity = "1";
            if (items.length) {
              blk.url = items[0].url;
              syncHidden();
              render();
            }
          };
          imgZone.addEventListener("drop", (e) => { e.preventDefault(); imgZone.classList.remove("dragover"); handleFiles(e.dataTransfer.files); });
          fInp.addEventListener("change", () => handleFiles(fInp.files));
        }

        // Move & delete buttons
        card.querySelectorAll("[data-move]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const delta = parseInt(btn.dataset.move, 10);
            const target = idx + delta;
            if (target < 0 || target >= blocks.length) return;
            [blocks[idx], blocks[target]] = [blocks[target], blocks[idx]];
            syncHidden();
            render();
          });
        });
        card.querySelector("[data-remove]").addEventListener("click", () => {
          blocks.splice(idx, 1);
          if (!blocks.length) blocks.push({ type: "paragraph", text: "" });
          syncHidden();
          render();
        });

        listEl.appendChild(card);
      });
      syncHidden();
    }

    root.querySelectorAll("[data-add-block]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const t = btn.dataset.addBlock;
        const item = t === "image" ? { type: "image", url: "", caption: "" } : t === "embed" ? { type: "embed", url: "" } : { type: t, text: "" };
        blocks.push(item);
        render();
        const last = listEl.lastElementChild;
        if (last) {
          last.scrollIntoView({ behavior: "smooth", block: "nearest" });
          const focusable = last.querySelector("textarea, input[type='text'], input[type='url']");
          if (focusable) focusable.focus();
        }
      });
    });

    const form = root.closest("form");
    if (form) form.addEventListener("submit", () => syncHidden());
    render();
  }

  /* ── 3. Multi-Image Drag-and-Drop WebP Gallery ── */
  function initGalleryBuilder() {
    const root = document.querySelector("[data-gallery-builder]");
    if (!root) return;

    const uploadUrl = root.dataset.uploadUrl;
    const hiddenInput = document.getElementById("id_gallery_json");
    const dropzone = root.querySelector(".ed-dropzone");
    const fileInput = root.querySelector("input[type='file']");
    const grid = root.querySelector(".ed-gallery-grid");

    let gallery = [];
    try {
      gallery = JSON.parse(root.dataset.initialGallery || "[]");
    } catch (_e) {
      gallery = [];
    }

    function sync() {
      if (hiddenInput) hiddenInput.value = JSON.stringify(gallery);
    }

    function render() {
      grid.innerHTML = "";
      gallery.forEach((img, idx) => {
        const el = document.createElement("div");
        el.className = "ed-gallery-item";
        el.innerHTML = `<img src="${escapeHtml(img.url)}" alt=""><button type="button" class="ed-gallery-del" title="حذف">✕</button><input type="text" placeholder="وصف الصورة..." value="${escapeHtml(img.caption || "")}">`;
        el.querySelector(".ed-gallery-del").addEventListener("click", () => {
          gallery.splice(idx, 1);
          render();
        });
        el.querySelector("input").addEventListener("input", (e) => {
          img.caption = e.target.value;
          sync();
        });
        grid.appendChild(el);
      });
      sync();
    }

    async function handleFiles(files) {
      if (!files || !files.length) return;
      dropzone.style.opacity = "0.6";
      const items = await uploadInlineImages(files, uploadUrl);
      dropzone.style.opacity = "1";
      items.forEach((it) => gallery.push({ id: it.id, url: it.url, caption: it.title || "" }));
      render();
    }

    dropzone.addEventListener("click", () => fileInput.click());
    dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => { e.preventDefault(); dropzone.classList.remove("dragover"); handleFiles(e.dataTransfer.files); });
    fileInput.addEventListener("change", () => { handleFiles(fileInput.files); fileInput.value = ""; });

    render();
  }

  /* ── 4. Local Drag & Drop Preview Zones (Cover Image, Ad Banners) ── */
  function initDropzones() {
    document.querySelectorAll("[data-file-dropzone]").forEach((zone) => {
      const input = zone.querySelector("input[type='file']");
      const preview = zone.querySelector(".ed-dropzone-preview");
      const previewImg = preview ? preview.querySelector("img") : null;
      const emptyBox = zone.querySelector(".ed-dropzone-empty");
      if (!input) return;

      function showFile(file) {
        if (!file || !file.type.startsWith("image/")) return;
        const reader = new FileReader();
        reader.onload = (ev) => {
          if (previewImg) previewImg.src = ev.target.result;
          if (preview) preview.classList.add("has-img");
          if (emptyBox) emptyBox.style.display = "none";
        };
        reader.readAsDataURL(file);
      }

      zone.addEventListener("click", (e) => {
        if (e.target !== input) input.click();
      });
      zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("dragover"); });
      zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
      zone.addEventListener("drop", (e) => {
        e.preventDefault();
        zone.classList.remove("dragover");
        if (e.dataTransfer.files && e.dataTransfer.files.length) {
          input.files = e.dataTransfer.files;
          showFile(e.dataTransfer.files[0]);
        }
      });
      input.addEventListener("change", () => {
        if (input.files && input.files[0]) showFile(input.files[0]);
      });
    });
  }

  /* ── 5. Quick Duration Chips & Live Google SEO Preview ── */
  function initQuickDurations() {
    const chips = document.querySelectorAll("[data-add-hours]");
    const targetInput = document.getElementById("id_homepage_until");
    if (!chips.length || !targetInput) return;

    chips.forEach((chip) => {
      chip.addEventListener("click", () => {
        const hrs = parseInt(chip.dataset.addHours, 10);
        const d = new Date(Date.now() + hrs * 3600000);
        const pad = (n) => String(n).padStart(2, "0");
        targetInput.value = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
        chips.forEach((c) => c.classList.remove("active"));
        chip.classList.add("active");
      });
    });
  }

  function initSeoLivePreview() {
    const titleIn = document.getElementById("id_title");
    const metaTitleIn = document.getElementById("id_meta_title");
    const excerptIn = document.getElementById("id_excerpt");
    const metaDescIn = document.getElementById("id_meta_description");
    const seoTitle = document.getElementById("seo-preview-title");
    const seoDesc = document.getElementById("seo-preview-desc");
    if (!seoTitle || !seoDesc) return;

    function sync() {
      seoTitle.textContent = (metaTitleIn && metaTitleIn.value.trim()) || (titleIn && titleIn.value.trim()) || "عنوان الخبر في نتائج بحث جوجل — هزازي سبورت";
      seoDesc.textContent = (metaDescIn && metaDescIn.value.trim()) || (excerptIn && excerptIn.value.trim()) || "ملخص الخبر الرياضي كما سيظهر للمستخدمين في محرك البحث جوجل ومواقع التواصل...";
    }
    [titleIn, metaTitleIn, excerptIn, metaDescIn].forEach((el) => el && el.addEventListener("input", sync));
    sync();
  }

  /* ── 6. Client-Side Validation (Zero Reload / Zero Data Loss + Scroll to Red Error) ── */
  function initClientValidation() {
    const form = document.getElementById("news-editor-form");
    if (!form) return;
    form.setAttribute("novalidate", "novalidate");

    function clearErrors() {
      form.querySelectorAll(".ed-field-invalid").forEach((el) => el.classList.remove("ed-field-invalid"));
      form.querySelectorAll(".ed-inline-error").forEach((el) => el.remove());
    }

    function markInvalid(el, message, focusTarget) {
      if (!el) return;
      el.classList.remove("ed-field-invalid");
      void el.offsetWidth;
      el.classList.add("ed-field-invalid");
      const msg = document.createElement("div");
      msg.className = "ed-inline-error";
      msg.innerHTML = `<span>⚠️</span><span>${escapeHtml(message)}</span>`;
      el.insertAdjacentElement("afterend", msg);
      el.scrollIntoView({ behavior: "smooth", block: "center" });
      const tgt = focusTarget || el;
      setTimeout(() => tgt && typeof tgt.focus === "function" && tgt.focus({ preventScroll: true }), 260);
    }

    form.addEventListener("input", (e) => {
      const target = e.target;
      if (target.classList && target.classList.contains("ed-field-invalid")) {
        target.classList.remove("ed-field-invalid");
        const next = target.nextElementSibling;
        if (next && next.classList.contains("ed-inline-error")) next.remove();
      }
      const blkCard = target.closest && target.closest("[data-block-builder]");
      if (blkCard && blkCard.classList.contains("ed-field-invalid")) {
        blkCard.classList.remove("ed-field-invalid");
        const next = blkCard.nextElementSibling;
        if (next && next.classList.contains("ed-inline-error")) next.remove();
      }
    });

    form.addEventListener("submit", (e) => {
      clearErrors();
      const titleEl = document.getElementById("id_title");
      if (titleEl && !titleEl.value.trim()) {
        e.preventDefault();
        markInvalid(titleEl, "يرجى إدخال العنوان الرئيسي للخبر قبل الحفظ.");
        return;
      }

      const bodyEl = document.getElementById("id_body");
      const builderEl = document.querySelector("[data-block-builder]");
      if (builderEl && bodyEl && !bodyEl.value.trim()) {
        e.preventDefault();
        const firstInput = builderEl.querySelector("textarea, input[type='text'], input[type='url']");
        markInvalid(builderEl, "يرجى كتابة فقرة واحدة أو إضافة صورة واحدة على الأقل داخل محتوى الخبر.", firstInput);
        return;
      }

      const statusEl = document.getElementById("id_status");
      const pubAtEl = document.getElementById("id_published_at");
      if (statusEl && statusEl.value === "scheduled" && pubAtEl && !pubAtEl.value.trim()) {
        e.preventDefault();
        markInvalid(pubAtEl, "عند اختيار الحالة (مجدول)، يرجى تحديد موعد النشر أولاً.");
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initAsyncPickers();
    initBlockBuilder();
    initGalleryBuilder();
    initDropzones();
    initQuickDurations();
    initSeoLivePreview();
    initClientValidation();
  });
})();
