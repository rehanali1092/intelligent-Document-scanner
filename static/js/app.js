function setupImports(appendPages) {
  const imageButton = document.querySelector('#scan-image');
  const imageInput = document.querySelector('#image-input');
  const folderButton = document.querySelector('#scan-folder');
  const folderForm = document.querySelector('#folder-form');
  const folderInput = document.querySelector('#folder-input');
  const zone = document.querySelector('#drop-zone');
  const status = document.querySelector('#import-status');

  function showFolder(open) {
    folderForm.hidden = !open;
    folderButton.setAttribute('aria-expanded', String(open));
    if (open) folderInput.focus();
  }

  async function submitSelection(input) {
    if (!input.files.length || imageButton.disabled) return;
    const folder = input === folderInput;
    status.textContent = folder ? 'Scanning folder…' : 'Scanning image…';
    status.hidden = false;
    status.classList.remove('error');
    imageButton.disabled = folderButton.disabled = true;
    showFolder(false);
    try {
      const response = await fetch(input.form.action, {
        method: 'POST',
        headers: {Accept: 'application/json'},
        body: new FormData(input.form),
      });
      const result = response.headers.get('Content-Type')?.includes('application/json') ? await response.json() : {};
      if (!response.ok || !Array.isArray(result.pages)) throw new Error(result.error || 'Could not import the images.');
      appendPages(result.pages);
      const skipped = result.pages.filter(page => page.error).length;
      status.textContent = skipped ? (result.pages.length - skipped) + ' imported · ' + skipped + ' skipped' : '';
      status.hidden = !skipped;
    } catch (error) {
      status.classList.add('error');
      status.textContent = error.message;
    } finally {
      input.value = '';
      imageButton.disabled = folderButton.disabled = false;
    }
  }

  imageButton.addEventListener('click', () => imageInput.click());
  folderButton.addEventListener('click', () => showFolder(folderForm.hidden));
  imageInput.addEventListener('change', () => submitSelection(imageInput));
  folderInput.addEventListener('change', () => submitSelection(folderInput));
  document.addEventListener('click', event => {
    if (!event.target.closest('.folder-import')) showFolder(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !folderForm.hidden) {
      showFolder(false);
      folderButton.focus();
    }
  });
  window.addEventListener('pageshow', event => {
    if (!event.persisted) return;
    imageInput.value = folderInput.value = '';
    imageButton.disabled = folderButton.disabled = false;
    status.hidden = true;
  });
  zone.addEventListener('dragover', event => {
    event.preventDefault();
    if (!imageButton.disabled) zone.classList.add('dragover');
  });
  zone.addEventListener('dragleave', event => {
    if (!zone.contains(event.relatedTarget)) zone.classList.remove('dragover');
  });
  zone.addEventListener('drop', event => {
    event.preventDefault();
    zone.classList.remove('dragover');
    if (imageButton.disabled || !event.dataTransfer.files.length) return;
    const selection = new DataTransfer();
    selection.items.add(event.dataTransfer.files[0]);
    imageInput.files = selection.files;
    submitSelection(imageInput);
  });
}

function setupWorkspace() {
  const editor = document.querySelector('#corner-editor');
  const photo = editor.querySelector('image');
  const outline = editor.querySelector('polygon');
  const originalPlaceholder = document.querySelector('#original-placeholder');
  const originalTitle = document.querySelector('#original-heading');
  const compareSource = document.querySelector('#compare-source');
  const editCorners = document.querySelector('#edit-corners');
  const preview = document.querySelector('#scan-preview');
  const inspect = document.querySelector('#inspect-scan');
  const inspector = document.querySelector('#scan-inspector');
  const inspectorImage = inspector.querySelector('img');
  inspect.addEventListener('click', () => {
    if (preview.hidden || !preview.src) return;
    inspectorImage.src = preview.src;
    inspector.showModal();
    inspectorImage.parentElement.scrollTo(0, 0);
  });
  inspector.addEventListener('close', () => inspectorImage.removeAttribute('src'));
  const previewPlaceholder = document.querySelector('#preview-placeholder');
  const previewTitle = document.querySelector('#preview-title');
  const name = document.querySelector('#active-name');
  const feedback = document.querySelector('#page-feedback');
  const apply = document.querySelector('#apply-corners');
  const reset = document.querySelector('#reset-corners');
  const showDetection = document.querySelector('#show-detection');
  const showCorrected = document.querySelector('#show-corrected');
  const showEnhanced = document.querySelector('#show-enhanced');
  const rotateLeft = document.querySelector('#rotate-left');
  const rotateRight = document.querySelector('#rotate-right');
  const geometryStatus = document.querySelector('#geometry-status');
  const mode = document.querySelector('#scan-mode');
  const enhance = document.querySelector('#enhance');
  const confirmAll = document.querySelector('#confirm-all');
  const confirmStatus = document.querySelector('#batch-confirm-status');
  const progress = document.querySelector('#corner-progress');
  const progressPercent = document.querySelector('#corner-progress-percent');
  const progressCount = document.querySelector('#corner-progress-count');
  const enhanceHint = document.querySelector('#enhance-hint');
  const stage = document.querySelector('#enhancement-stage');
  const stageSummary = document.querySelector('#enhancement-summary');
  const stageHeading = document.querySelector('#enhancement-heading');
  const pagePreviews = document.querySelector('#page-previews');
  const gallery = document.querySelector('#enhanced-gallery');
  const galleryTemplate = document.querySelector('#gallery-card-template');
  const compareSelected = document.querySelector('#compare-selected');
  const deselectAll = document.querySelector('#deselect-all');
  const enhanceSelected = document.querySelector('#enhance-selected');
  const galleryCards = new Map();
  const enhancementSelection = new Set();
  const back = document.querySelector('#back-to-corners');
  const download = document.querySelector('#download-scan');
  const saveAllImages = document.querySelector('#save-all-images');
  const exportAllPdf = document.querySelector('#export-all-pdf');
  const exportPagePdf = document.querySelector('#export-page-pdf');
  const exportStatus = document.querySelector('#export-status');
  const imageExportLinks = document.querySelector('#image-export-links');
  const imageExportFiles = document.querySelector('#image-export-files');
  const buttons = Array.from(document.querySelectorAll('.page-button'));
  const statuses = buttons.map(button => button.querySelector('.page-status'));
  const pageList = document.querySelector('#page-list');
  const pageCount = document.querySelector('#page-count');
  const emptyPages = document.querySelector('#empty-pages');
  const pageActions = document.querySelector('.page-actions');
  const listStatus = document.querySelector('#page-list-status');
  const moveUp = document.querySelector('#move-up');
  const moveDown = document.querySelector('#move-down');
  const remove = document.querySelector('#remove-page');
  const pageOrder = buttons.map((_, index) => index);
  const rowTemplate = document.querySelector('#page-row-template');
  const copyPoints = points => points.map(point => point.slice());

  const pageData = document.querySelector('#page-data');
  const pages = JSON.parse(pageData.textContent);
  const modeLabels = {colour: 'Colour', gray: 'Grayscale', bw: 'Black & white', ink: 'Black Ink'};
  const modeNames = {colour: 'colour', gray: 'grayscale', bw: 'black-and-white', ink: 'black-ink'};
  const workspaceKey = 'intelliscan.workspace.v2';

  function preparePage(page, restored = false) {
    if (page.error) return;
    if (!Object.hasOwn(modeLabels, page.mode)) page.mode = 'colour';
    const right = page.width - 1;
    const bottom = page.height - 1;
    page.initialPoints = page.corners || [
      [0, 0], [right, 0], [right, bottom], [0, bottom],
    ];
    if (restored) {
      page.busy = false;
      page.workingOn = '';
      return;
    }
    page.savedPoints = page.initialPoints;
    page.points = copyPoints(page.initialPoints);
    page.view = 'detection';
    page.exportView = 'corrected';
    page.mode = 'colour';
    page.confirmed = false;
    page.rotation = 0;
  }
  pages.forEach(page => preparePage(page));

  let active = -1;
  let drag = null;
  let enhancementBatch = null;
  let enhancementRunning = false;
  let enhancingIndex = -1;
  let exportRunning = false;
  let confirmingAll = false;
  let saveTimer;

  function saveWorkspace() {
    clearTimeout(saveTimer);
    try {
      sessionStorage.setItem(workspaceKey, JSON.stringify({
        items: pageOrder.map(index => pages[index]),
        active: pageOrder.indexOf(active),
      }));
      return true;
    } catch {
      return false;
    }
  }

  function restoreWorkspace() {
    try {
      const saved = JSON.parse(sessionStorage.getItem(workspaceKey));
      return Array.isArray(saved?.items) ? saved : null;
    } catch {
      return null;
    }
  }
  const cornerNames = ['Top-left', 'Top-right', 'Bottom-right', 'Bottom-left'];
  const zoomControls = document.querySelector('#corner-zoom');
  const zoomIn = document.querySelector('#zoom-in');
  const zoomOut = document.querySelector('#zoom-out');
  const zoomFit = document.querySelector('#zoom-fit');
  let zoom = 1;
  let viewCenter;
  let pan;

  function updateCornerView() {
    const page = pages[active];
    const width = page.width / zoom;
    const height = page.height / zoom;
    const x = Math.min(page.width - width, Math.max(0, viewCenter.x - width / 2));
    const y = Math.min(page.height - height, Math.max(0, viewCenter.y - height / 2));
    viewCenter = {x: x + width / 2, y: y + height / 2};
    editor.setAttribute('viewBox', [x - .5, y - .5, width, height].join(' '));
    editor.classList.toggle('zoomed', zoom > 1);
    zoomOut.disabled = zoomFit.disabled = zoom === 1;
    zoomIn.disabled = zoom >= 4;
    drawCorners();
  }

  function pointerInImage(event) {
    const matrix = editor.getScreenCTM();
    return matrix && new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
  }

  function setZoom(value, anchor = viewCenter) {
    if (!anchor || editor.hasAttribute('hidden') || drag || pan) return;
    zoom = Math.max(1, Math.min(4, value));
    viewCenter = {x: anchor.x, y: anchor.y};
    updateCornerView();
  }

  zoomIn.addEventListener('click', () => setZoom(zoom * Math.SQRT2));
  zoomOut.addEventListener('click', () => setZoom(zoom / Math.SQRT2));
  zoomFit.addEventListener('click', () => setZoom(1));
  editor.addEventListener('dblclick', event => {
    if (event.target === photo) setZoom(zoom * Math.SQRT2, pointerInImage(event));
  });
  editor.addEventListener('pointerdown', event => {
    if (event.target !== photo || zoom === 1 || event.button !== 0) return;
    const matrix = editor.getScreenCTM();
    if (!matrix) return;
    editor.setPointerCapture(event.pointerId);
    pan = {id: event.pointerId, x: event.clientX, y: event.clientY, scale: matrix.a};
  });
  editor.addEventListener('pointermove', event => {
    if (pan?.id !== event.pointerId) return;
    viewCenter.x -= (event.clientX - pan.x) / pan.scale;
    viewCenter.y -= (event.clientY - pan.y) / pan.scale;
    pan.x = event.clientX;
    pan.y = event.clientY;
    updateCornerView();
  });
  editor.addEventListener('lostpointercapture', event => {
    if (pan?.id === event.pointerId) pan = null;
  });

  const handles = cornerNames.map((label, index) => {
    const handle = document.createElementNS(editor.namespaceURI, 'circle');
    handle.setAttribute('vector-effect', 'non-scaling-stroke');
    handle.setAttribute('tabindex', '0');
    handle.setAttribute('role', 'button');
    handle.setAttribute('aria-label', label + ' corner');
    editor.append(handle);

    handle.addEventListener('pointerdown', event => {
      if (confirmingAll || pages[active]?.busy || event.button !== 0) return;
      handle.setPointerCapture(event.pointerId);
      drag = {pointer: event.pointerId, page: active};
    });
    handle.addEventListener('pointermove', event => {
      if (drag?.page !== active || drag.pointer !== event.pointerId) return;
      const point = pointerInImage(event);
      if (point) moveCorner(index, point.x, point.y);
    });
    handle.addEventListener('lostpointercapture', event => {
      if (drag?.pointer === event.pointerId) drag = null;
    });
    handle.addEventListener('keydown', event => {
      const directions = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
      const direction = directions[event.key];
      if (!direction) return;
      event.preventDefault();
      const page = pages[active];
      if (!page || page.error || page.busy) return;
      const [x, y] = page.points[index];
      const step = Math.max(1, Number(handle.getAttribute('r')) / 6) * (event.shiftKey ? 10 : 1);
      moveCorner(index, x + direction[0] * step, y + direction[1] * step);
    });
    return handle;
  });

  function drawCorners() {
    const page = pages[active];
    if (!page || page.error) return;
    const scale = editor.getScreenCTM()?.a || 1;
    outline.setAttribute('points', page.points.map(point => point.join(',')).join(' '));
    for (const [index, handle] of handles.entries()) {
      const [x, y] = page.points[index];
      handle.setAttribute('cx', x);
      handle.setAttribute('cy', y);
      handle.setAttribute('r', 9 / scale);
    }
  }

  function updateSidebar(pageIndex) {
    const page = pages[pageIndex];
    const status = statuses[pageIndex];
    if (page.error) return;
    if (!page.confirmed) {
      status.textContent = page.busy ? 'Applying…' : hasDetectedOutline(page) ? 'Pending' : 'Review corners';
      status.dataset.state = 'review';
    } else {
      const modes = enhancedModes(page);
      status.textContent = (modes ? 'Enhanced' : 'Confirmed') + ' · ' + modeLabels[page.mode];
      status.dataset.state = 'done';
    }
  }

  function hasDetectedOutline(page) {
    return page.detection_found && page.review_required === false && page.corners && !page.correction_error
      && page.points?.every(([x, y], index) => x === page.corners[index][0] && y === page.corners[index][1]);
  }

  function updateProgress() {
    const imported = pageOrder.filter(index => !pages[index].error);
    const confirmed = imported.filter(index => pages[index].confirmed && pages[index].scan_url).length;
    const total = imported.length;
    const pending = total - confirmed;
    const processing = confirmingAll || imported.some(index => pages[index].busy);
    const ready = total > 0 && pending === 0 && !processing;
    progress.max = Math.max(total, 1);
    progress.value = confirmed;
    progressPercent.textContent = (total ? Math.round(100 * confirmed / total) : 0) + '%';
    progressCount.textContent = confirmed + ' of ' + total + ' confirmed · ' + pending + ' pending';
    if (!ready) enhancementBatch = null;
    const enhanced = imported.filter(index => enhancedModes(pages[index])).length;
    stage.hidden = enhancementBatch === null;
    pagePreviews.hidden = feedback.hidden = !stage.hidden;
    enhance.disabled = !ready || enhancementRunning || (!stage.hidden && enhanced === total);
    exportAllPdf.hidden = saveAllImages.hidden = total < 2;
    exportAllPdf.disabled = saveAllImages.disabled = !ready || enhancementRunning || exportRunning;
    const batchReady = imported.filter(index => !pages[index].confirmed && hasDetectedOutline(pages[index])).length;
    confirmAll.disabled = !batchReady || processing || enhancementRunning;
    confirmAll.title = batchReady === pending ? 'Review the detected outlines before confirming'
      : 'Use Apply Corners to confirm pages marked for individual review';
    confirmAll.textContent = confirmingAll ? 'Confirming Corners…'
      : batchReady === pending ? 'Confirm All Corners' : 'Confirm Detected Corners';
    enhance.textContent = enhancementRunning ? 'Enhancing…' : enhanced && enhanced === total ? 'View Enhanced Documents' : 'Enhance Documents';
    enhanceHint.textContent = !total ? 'Add images to begin.'
      : pending ? 'Confirm ' + pending + ' remaining ' + (pending === 1 ? 'page' : 'pages') + ' to unlock enhancement.'
        : processing ? 'Finishing geometric correction.' : 'All corners confirmed.';
    renderGallery();
  }

  function renderFeedback() {
    const page = pages[active];
    const message = page?.enhanceError || page?.message || page?.error || page?.correction_error;
    feedback.classList.toggle('error', Boolean(page?.error || page?.correction_error || page?.applyError || page?.enhanceError));
    feedback.textContent = page?.workingOn || message
      || (page?.dirty ? 'Apply corners to update the corrected preview.' : '')
      || (page?.original_url && !page.detection_found && !page.confirmed
        ? 'No reliable outline found. Move the dashed guide to the paper corners, then select Apply Corners.' : '')
      || (page?.detection_found && page.review_required !== false && !page.confirmed
        ? 'Check that all writing is inside the outline, then select Apply Corners.' : '')
      || (page?.original_url && !page.confirmed ? 'Review the detected outline, then select Apply Corners to confirm.' : '');
    const canEdit = Boolean(page?.original_url && !page.busy && !confirmingAll);
    reset.disabled = !canEdit;
    apply.disabled = !canEdit;
  }

  function correctedSource(page) {
    return page.scan_modes?.[page.mode] || page.scan_url;
  }

  function enhancedModes(page) {
    return page?.confirmed && page.enhancement && page.enhancement.scanUrl === page.scan_url
      ? page.enhancement.modes : null;
  }

  function setScanView(page, view) {
    page.view = view;
    if (view !== 'detection') page.exportView = view;
  }

  function savedScanView(page) {
    return page.exportView === 'enhanced' && enhancedModes(page) ? 'enhanced' : 'corrected';
  }

  function savedScanModes(page) {
    return page && (savedScanView(page) === 'enhanced' ? enhancedModes(page) : page.scan_modes);
  }

  function renderGallery() {
    if (stage.hidden) return;
    const visible = pageOrder.filter(index => !pages[index].error)
      .map((index, position) => ({index, number: position + 1, src: enhancedModes(pages[index])?.[pages[index].mode]}))
      .filter(({src}) => src);
    const selected = visible.filter(({index}) => enhancementSelection.has(index)).length;
    compareSelected.disabled = !enhancedModes(pages[active]) || enhancementRunning;
    enhanceSelected.disabled = !selected || enhancementRunning;
    deselectAll.disabled = enhanceSelected.disabled;
    enhanceSelected.textContent = 'Enhance Selected (' + selected + ')';
    const visibleIndices = new Set(visible.map(({index}) => index));
    for (const [index, card] of galleryCards) {
      if (visibleIndices.has(index)) continue;
      card.remove();
      galleryCards.delete(index);
    }
    for (const [position, {index, number, src}] of visible.entries()) {
      const page = pages[index];
      let card = galleryCards.get(index);
      if (!card) {
        card = galleryTemplate.content.firstElementChild.cloneNode(true);
        const checkbox = card.querySelector('.gallery-select');
        checkbox.addEventListener('change', () => {
          if (checkbox.checked) enhancementSelection.add(index);
          else enhancementSelection.delete(index);
          setScanView(page, 'enhanced');
          selectPage(index);
        });
        galleryCards.set(index, card);
      }
      if (gallery.children[position] !== card) gallery.insertBefore(card, gallery.children[position] || null);
      const checkbox = card.querySelector('.gallery-select');
      checkbox.checked = enhancementSelection.has(index);
      checkbox.disabled = enhancementRunning;
      checkbox.setAttribute('aria-label', 'Select page ' + number + ' for enhancement');
      const label = card.querySelector('.gallery-card');
      label.toggleAttribute('data-selected', checkbox.checked);
      label.title = page.enhanceError || page.original_name;
      const image = card.querySelector('img');
      if (image.getAttribute('src') !== src) image.src = src;
      image.alt = 'Enhanced preview of page ' + number;
      card.querySelector('.gallery-page').textContent = 'Page ' + number;
      card.querySelector('.gallery-name').textContent = pageLabel(page);
      card.querySelector('.gallery-status').textContent = index === enhancingIndex
        ? 'Enhancing…' : 'Pass ' + (page.enhancement.passes || 1);
    }
  }

  function renderGeometry(page, corrected) {
    rotateLeft.disabled = rotateRight.disabled = !page?.confirmed || Boolean(page?.busy) || confirmingAll;
    const deskew = page?.deskew;
    geometryStatus.hidden = !corrected || !deskew;
    if (geometryStatus.hidden) return;
    geometryStatus.dataset.state = deskew.status;
    const angle = value => value.toFixed(2) + '°';
    const tolerance = '±' + deskew.tolerance_degrees + '°';
    let message;
    if (deskew.status === 'corrected') {
      message = 'Deskew verified · ' + angle(deskew.before_degrees) + ' → ' + angle(deskew.after_degrees) + ' (tolerance ' + tolerance + ').';
    } else if (deskew.status === 'level') {
      message = 'Already level · ' + angle(deskew.before_degrees) + ' (tolerance ' + tolerance + ').';
    } else if (deskew.reason === 'insufficient_lines') {
      message = 'Deskew unverified · Too few consistent horizontal lines.';
    } else if (deskew.reason === 'size_limit') {
      message = 'Deskew unverified · The padded scan would exceed the image size limit.';
    } else {
      const measured = deskew.after_degrees === null ? 'no reliable residual angle' : angle(deskew.after_degrees);
      message = 'Deskew unverified · ' + angle(deskew.before_degrees) + ' → ' + measured + ' after attempted correction. Showing the crop before deskew.';
    }
    geometryStatus.textContent = (page.rotation ? 'Rotation ' + page.rotation + '° · ' : '') + message;
  }

  function renderPreview() {
    const page = pages[active];
    const corrected = page?.view === 'corrected';
    const modes = enhancedModes(page);
    const comparing = page?.view === 'enhanced' && Boolean(modes);
    const url = comparing ? modes[page.mode] : corrected ? correctedSource(page) : page?.processed_url;
    previewTitle.textContent = comparing ? 'Enhanced Preview' : corrected ? 'Corrected Preview'
      : page?.original_url && !page.detection_found ? 'Original Preview' : 'Detection Preview';
    originalTitle.textContent = comparing ? 'Corrected Scan' : 'Original Image';
    editor.toggleAttribute('hidden', comparing || !page?.original_url);
    zoomControls.hidden = comparing || !page?.original_url;
    editor.classList.toggle('manual-guide', Boolean(page?.original_url && !page.detection_found && !page.confirmed));
    compareSource.hidden = !comparing;
    reset.hidden = apply.hidden = comparing;
    editCorners.hidden = !comparing;
    if (comparing) {
      const source = page.mode === 'ink' ? page.scan_modes.colour : correctedSource(page);
      if (compareSource.getAttribute('src') !== source) compareSource.src = source;
    }
    showDetection.disabled = !page?.processed_url;
    showCorrected.disabled = !page?.scan_url;
    showEnhanced.disabled = !modes;
    mode.disabled = !page?.scan_modes;
    for (const option of mode.options) {
      option.disabled = !savedScanModes(page)?.[option.value];
    }
    mode.value = page?.mode || 'colour';
    showDetection.setAttribute('aria-pressed', String(!corrected && !comparing));
    showCorrected.setAttribute('aria-pressed', String(corrected));
    showEnhanced.setAttribute('aria-pressed', String(comparing));
    preview.hidden = !url;
    previewPlaceholder.hidden = Boolean(url);
    previewPlaceholder.textContent = page?.error ? 'This file could not be scanned.' : 'No scan yet';
    if (url && preview.getAttribute('src') !== url) preview.src = url;
    if (!url) preview.removeAttribute('src');
    preview.alt = url ? previewTitle.textContent : '';
    download.hidden = (!corrected && !comparing) || !url;
    exportPagePdf.hidden = download.hidden;
    inspect.hidden = download.hidden;
    exportPagePdf.disabled = !page?.confirmed || Boolean(page?.busy) || confirmingAll || exportRunning;
    if (!download.hidden) {
      const stem = page.original_name.split('/').pop().replace(/\.[^.]+$/, '');
      download.href = url;
      download.download = stem + (comparing ? '-enhanced-' : '-scan-') + modeNames[page.mode] + '.png';
      download.textContent = 'Download ' + modeLabels[page.mode] + ' PNG';
    } else {
      download.removeAttribute('href');
    }
    renderGeometry(page, corrected || comparing);
  }

  function selectPage(index) {
    active = index;
    drag = null;
    pan = null;
    const page = pages[active];
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
    name.textContent = page ? pageLabel(page) : 'Scan workspace';
    name.title = page?.original_name || '';
    // SVG elements use the attribute directly, unlike HTMLElement.hidden.
    editor.toggleAttribute('hidden', !page?.original_url);
    originalPlaceholder.hidden = Boolean(page?.original_url);
    originalPlaceholder.textContent = page ? 'Image unavailable' : 'Drop a photo here';
    if (page?.original_url) {
      zoom = 1;
      viewCenter = {x: page.width / 2, y: page.height / 2};
      photo.setAttribute('x', '-0.5');
      photo.setAttribute('y', '-0.5');
      photo.setAttribute('width', page.width);
      photo.setAttribute('height', page.height);
      photo.setAttribute('href', page.original_url);
      updateCornerView();
    } else {
      photo.removeAttribute('href');
    }
    renderPreview();
    renderFeedback();
    updatePageActions();
  }

  function pageLabel(page) {
    return page.original_name.split('/').pop();
  }

  function updatePageActions() {
    const position = pageOrder.indexOf(active);
    const empty = pageOrder.length === 0;
    pageCount.textContent = pageOrder.length;
    pageList.hidden = pageActions.hidden = pageCount.hidden = empty;
    emptyPages.hidden = !empty;
    moveUp.disabled = position <= 0;
    moveDown.disabled = position < 0 || position === pageOrder.length - 1;
    remove.disabled = position < 0;
    let number = 0;
    for (const index of pageOrder) {
      const page = pages[index];
      const label = buttons[index].querySelector('.page-number');
      label.hidden = Boolean(page.error);
      if (!page.error) label.textContent = 'Page ' + ++number;
    }
    updateProgress();
    saveWorkspace();
  }

  function reorderPage(index, destination) {
    const position = pageOrder.indexOf(index);
    if (position < 0 || destination < 0 || destination >= pageOrder.length || position === destination) return;
    pageOrder.splice(position, 1);
    const next = buttons[pageOrder[destination]]?.parentElement || null;
    const row = buttons[index].parentElement;
    pageList.insertBefore(row, next);
    pageOrder.splice(destination, 0, index);
    selectPage(index);
    row.scrollIntoView({block: 'nearest'});
    listStatus.textContent = pageLabel(pages[index]) + ' is page ' + (destination + 1) + ' of ' + pageOrder.length + '.';
  }

  function setupPageDragging() {
    let gesture = null;
    let marker = null;
    let frame = 0;

    function clearMarker() {
      marker?.classList.remove('drop-before', 'drop-after');
      marker = null;
    }

    function targetAt(y) {
      const rows = gesture.otherRows;
      const before = rows.findIndex(row => {
        const bounds = row.getBoundingClientRect();
        return y < bounds.top + bounds.height / 2;
      });
      if (before >= 0) return {row: rows[before], position: before, side: 'drop-before'};
      return {row: rows[rows.length - 1], position: rows.length, side: 'drop-after'};
    }

    function isOverList(x, y, bounds) {
      return x >= bounds.left - 12 && x <= bounds.right + 12
        && y >= bounds.top - 12 && y <= bounds.bottom + 12;
    }

    function paintDrag() {
      frame = 0;
      clearMarker();
      const {x, y} = gesture;
      const bounds = pageList.getBoundingClientRect();
      if (!isOverList(x, y, bounds)) return;
      const {row, side} = targetAt(y);
      row.classList.add(side);
      marker = row;
      const margin = Math.min(32, bounds.height / 4);
      const velocity = y < bounds.top + margin ? -9 : y > bounds.bottom - margin ? 9 : 0;
      const lastScroll = pageList.scrollTop;
      pageList.scrollTop += velocity;
      if (pageList.scrollTop !== lastScroll) frame = requestAnimationFrame(paintDrag);
    }

    function finishDrag(event, drop) {
      if (gesture?.pointer !== event.pointerId) return;
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      clearMarker();
      const {index, started} = gesture;
      const bounds = pageList.getBoundingClientRect();
      const position = drop && started && isOverList(event.clientX, event.clientY, bounds)
        ? targetAt(event.clientY).position : null;
      buttons[index].parentElement?.classList.remove('dragging-page');
      pageList.removeAttribute('data-reordering');
      gesture = null;
      if (position !== null) reorderPage(index, position);
    }

    function bind(button, index) {
      button.addEventListener('pointerdown', event => {
        if (gesture || pageOrder.length < 2 || event.button !== 0) return;
        if (event.pointerType !== 'mouse' && !event.target.closest('.page-grip, .page-thumbnail')) return;
        const {clientX: x, clientY: y, pointerId: pointer} = event;
        gesture = {index, pointer, x, y, startY: y, started: false};
        button.setPointerCapture(pointer);
      });
      button.addEventListener('pointermove', event => {
        if (gesture?.pointer !== event.pointerId) return;
        if (!gesture.started) {
          if (Math.abs(event.clientY - gesture.startY) < 5) return;
          gesture.started = true;
          gesture.otherRows = pageOrder.filter(id => id !== index).map(id => buttons[id].parentElement);
          button.parentElement.classList.add('dragging-page');
          pageList.setAttribute('data-reordering', '');
        }
        gesture.x = event.clientX;
        gesture.y = event.clientY;
        if (!frame) frame = requestAnimationFrame(paintDrag);
      });
      button.addEventListener('pointerup', event => finishDrag(event, true));
      button.addEventListener('lostpointercapture', event => finishDrag(event, false));
      button.addEventListener('pointercancel', event => finishDrag(event, false));
    }
    function cancel() {
      if (gesture) finishDrag({pointerId: gesture.pointer}, false);
    }
    return {bind, cancel};
  }

  const pageDragging = setupPageDragging();
  function moveSelectedPage(step) {
    pageDragging.cancel();
    reorderPage(active, pageOrder.indexOf(active) + step);
  }
  moveUp.addEventListener('click', () => moveSelectedPage(-1));
  moveDown.addEventListener('click', () => moveSelectedPage(1));
  remove.addEventListener('click', () => {
    pageDragging.cancel();
    const position = pageOrder.indexOf(active);
    if (position < 0) return;
    const label = pageLabel(pages[active]);
    buttons[active].parentElement.remove();
    enhancementSelection.delete(active);
    pageOrder.splice(position, 1);
    const next = pageOrder[Math.min(position, pageOrder.length - 1)] ?? -1;
    selectPage(next);
    const target = next < 0 ? document.querySelector('#scan-image') : buttons[next];
    target.focus();
    listStatus.textContent = label + ' removed from Pages.';
  });

  function moveCorner(index, x, y) {
    const page = pages[active];
    if (page.busy || confirmingAll) return;
    x = Math.max(0, Math.min(page.width - 1, x));
    y = Math.max(0, Math.min(page.height - 1, y));
    if (x === page.points[index][0] && y === page.points[index][1]) return;
    page.points[index] = [x, y];
    updateCornerDraft(page);
  }

  function updateCornerDraft(page) {
    page.dirty = page.points.some(([px, py], i) => px !== page.savedPoints[i][0] || py !== page.savedPoints[i][1]);
    page.confirmed = false;
    page.message = '';
    page.applyError = false;
    page.enhanceError = '';
    drawCorners();
    renderPreview();
    renderFeedback();
    updateSidebar(active);
    updateProgress();
    clearTimeout(saveTimer);
    saveTimer = setTimeout(saveWorkspace, 180);
  }

  function bindPageButton(button, index) {
    button.addEventListener('click', () => selectPage(index));
    pageDragging.bind(button, index);
    updateSidebar(index);
  }

  function appendPages(items, savedActive = null) {
    pageDragging.cancel();
    for (const page of items) {
      const index = pages.length;
      preparePage(page, savedActive !== null);
      const row = rowTemplate.content.firstElementChild.cloneNode(true);
      const button = row.querySelector('.page-button');
      const thumbnail = button.querySelector('.page-thumbnail');
      button.dataset.page = index;
      button.title = page.original_name;
      button.querySelector('.page-name').textContent = pageLabel(page);
      if (page.thumbnail_url) {
        thumbnail.src = page.thumbnail_url;
        thumbnail.hidden = false;
      } else {
        button.querySelector('.missing-thumb').hidden = false;
      }
      const status = button.querySelector('.page-status');
      if (page.error) {
        status.textContent = 'Skipped';
        status.dataset.state = 'error';
      }
      pages.push(page);
      pageOrder.push(index);
      buttons.push(button);
      statuses.push(status);
      pageList.append(row);
      bindPageButton(button, index);
    }
    if (savedActive !== null && pageOrder[savedActive] !== undefined) {
      selectPage(pageOrder[savedActive]);
    } else if (active < 0 || pages[active].error) {
      selectPage(pageOrder.find(index => !pages[index].error) ?? pageOrder[0] ?? -1);
    } else {
      updatePageActions();
    }
  }

  buttons.forEach(bindPageButton);
  new ResizeObserver(drawCorners).observe(editor);
  reset.addEventListener('click', () => {
    const page = pages[active];
    if (confirmingAll || !page?.points || page.busy) return;
    if (page.points.every(([x, y], i) => x === page.initialPoints[i][0] && y === page.initialPoints[i][1])) return;
    page.points = copyPoints(page.initialPoints);
    updateCornerDraft(page);
  });

  async function correctPage(index, rotationChange = 0) {
    const page = pages[index];
    const rotating = rotationChange !== 0;
    if (!page?.original_url || page.busy || (rotating && !page.confirmed)) return false;
    const points = copyPoints(rotating ? page.savedPoints : page.points);
    const rotation = (page.rotation + rotationChange + 360) % 360;
    page.busy = true;
    page.workingOn = rotating ? 'Rotating page…' : 'Applying corners and checking skew…';
    if (!rotating) page.confirmed = false;
    page.message = '';
    page.applyError = false;
    if (active === index) {
      renderPreview();
      renderFeedback();
    }
    updateSidebar(index);
    updateProgress();
    saveWorkspace();
    try {
      const response = await fetch(page.adjust_url, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({corners: points, rotation}),
      });
      const result = response.headers.get('Content-Type')?.includes('application/json') ? await response.json() : {};
      if (!response.ok || !result.url) throw new Error(result.error || 'Could not correct the page.');
      page.scan_url = result.url;
      page.scan_modes = result.scan_modes;
      page.enhanceUrl = result.enhance_url;
      page.enhancement = null;
      page.enhanceError = '';
      page.rotation = result.rotation;
      page.deskew = result.deskew;
      page.savedPoints = points;
      page.dirty = false;
      page.correction_error = null;
      setScanView(page, 'corrected');
      page.confirmed = true;
      page.message = rotating ? 'Page rotated.' : 'Corners confirmed.';
      return true;
    } catch (error) {
      page.message = error.message;
      page.applyError = true;
      return false;
    } finally {
      page.busy = false;
      page.workingOn = '';
      updateSidebar(index);
      updateProgress();
      saveWorkspace();
      if (active === index) {
        renderPreview();
        renderFeedback();
      }
    }
  }

  apply.addEventListener('click', () => { if (!apply.disabled) return correctPage(active); });
  rotateLeft.addEventListener('click', () => { if (!rotateLeft.disabled) return correctPage(active, -90); });
  rotateRight.addEventListener('click', () => { if (!rotateRight.disabled) return correctPage(active, 90); });

  confirmAll.addEventListener('click', async () => {
    if (confirmAll.disabled) return;
    const pending = pageOrder.filter(index => !pages[index].confirmed && hasDetectedOutline(pages[index]));
    confirmingAll = true;
    confirmStatus.hidden = false;
    confirmStatus.textContent = 'Applying the reviewed outlines…';
    updateProgress();
    renderPreview();
    renderFeedback();
    let confirmed = 0;
    let failed = 0;
    try {
      for (const index of pending) {
        if (!pageOrder.includes(index)) continue;
        if (await correctPage(index)) confirmed++;
        else failed++;
      }
      const remaining = pageOrder.filter(index => !pages[index].error && !pages[index].confirmed).length;
      confirmStatus.textContent = remaining === 0 ? 'All page corners confirmed.'
        : failed ? confirmed + ' confirmed. Review the ' + failed + ' pages that could not be applied.'
          : confirmed + ' confirmed. ' + remaining + ' still need corner review.';
    } finally {
      confirmingAll = false;
      updateProgress();
      renderPreview();
      renderFeedback();
    }
  });

  showDetection.addEventListener('click', () => {
    setScanView(pages[active], 'detection');
    renderPreview();
    renderFeedback();
    saveWorkspace();
  });
  showCorrected.addEventListener('click', () => {
    setScanView(pages[active], 'corrected');
    renderPreview();
    renderFeedback();
    saveWorkspace();
  });
  editCorners.addEventListener('click', () => showCorrected.click());
  showEnhanced.addEventListener('click', () => {
    if (!enhancedModes(pages[active])) return;
    setScanView(pages[active], 'enhanced');
    renderPreview();
    renderFeedback();
    saveWorkspace();
  });
  mode.addEventListener('change', () => {
    const page = pages[active];
    page.mode = mode.value;
    setScanView(page, savedScanView(page));
    updateSidebar(active);
    renderPreview();
    renderFeedback();
    renderGallery();
    if (!saveWorkspace()) feedback.textContent = 'Mode applied for this visit. Browser storage is unavailable.';
  });

  function setExportRunning(running) {
    exportRunning = running;
    updateProgress();
    renderPreview();
  }

  async function downloadPdf(indices) {
    if (exportRunning || !indices.length) return;
    const selection = indices.map(index => {
      const page = pages[index];
      const modes = savedScanModes(page);
      return {scan: modes?.colour?.split('/').pop(), name: page.original_name, mode: page.mode};
    });
    setExportRunning(true);
    imageExportLinks.hidden = true;
    exportStatus.hidden = false;
    exportStatus.classList.remove('error');
    exportStatus.textContent = 'Preparing ' + selection.length + ' ' + (selection.length === 1 ? 'page…' : 'pages…');
    try {
      const response = await fetch(pageData.dataset.pdfUrl, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(selection),
      });
      if (!response.ok) {
        const error = response.headers.get('Content-Type')?.includes('application/json') ? await response.json() : {};
        throw new Error(error.error || 'Could not export the scans.');
      }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = url;
      const disposition = response.headers.get('Content-Disposition') || '';
      link.download = /filename="?([^";]+)"?/i.exec(disposition)?.[1] || 'intelliscan-scans.pdf';
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      exportStatus.textContent = 'PDF download started.';
    } catch (error) {
      exportStatus.classList.add('error');
      exportStatus.textContent = error.message;
    } finally {
      setExportRunning(false);
    }
  }

  function showImageDownloads(images) {
    imageExportFiles.replaceChildren();
    for (const {name, url} of images) {
      const item = document.createElement('li');
      if (url) {
        const link = document.createElement('a');
        link.href = url;
        link.download = name;
        link.textContent = name;
        item.append(link);
      } else {
        item.textContent = name + ' is unavailable.';
      }
      imageExportFiles.append(item);
    }
    imageExportLinks.hidden = !imageExportFiles.children.length;
    imageExportLinks.open = true;
  }

  async function savePng(directory, existing, image) {
    if (!image.url) throw new Error(image.name + ' is unavailable.');
    const response = await fetch(image.url);
    if (!response.ok) throw new Error('Could not load ' + image.name + '.');
    const bytes = await response.blob();
    let name = image.name;
    for (let suffix = 2; existing.has(name.toLowerCase()); suffix++) {
      name = image.name.slice(0, -4) + '-' + suffix + '.png';
    }
    const file = await directory.getFileHandle(name, {create: true});
    const stream = await file.createWritable();
    try {
      await stream.write(bytes);
      await stream.close();
    } catch (error) {
      await stream.abort().catch(() => {});
      throw error;
    }
    existing.add(name.toLowerCase());
  }

  saveAllImages.addEventListener('click', async () => {
    if (saveAllImages.disabled) return;
    const ordered = pageOrder.filter(index => pages[index].confirmed);
    const digits = Math.max(3, String(ordered.length).length);
    const images = ordered.map((index, position) => {
      const page = pages[index];
      const stem = pageLabel(page).replace(/\.[^.]+$/, '').replace(/[<>:"/\\|?*\x00-\x1f]/g, '_').trim().slice(0, 96) || 'scan';
      const number = String(position + 1).padStart(digits, '0');
      return {name: number + '_' + stem + '-' + modeNames[page.mode] + '.png', url: savedScanModes(page)?.[page.mode]};
    });
    exportStatus.hidden = false;
    exportStatus.classList.remove('error');
    imageExportLinks.hidden = true;
    if (typeof window.showDirectoryPicker !== 'function') {
      exportStatus.textContent = 'Download the numbered PNGs below.';
      showImageDownloads(images);
      return;
    }

    setExportRunning(true);
    let directory;
    let saved = 0;
    try {
      exportStatus.textContent = 'Choose where to save the scans.';
      directory = await window.showDirectoryPicker({mode: 'readwrite'});
      const existing = new Set();
      for await (const [name] of directory.entries()) existing.add(name.toLowerCase());
      for (const image of images) {
        exportStatus.textContent = 'Saving image ' + (saved + 1) + ' of ' + images.length + '…';
        await savePng(directory, existing, image);
        saved++;
      }
      exportStatus.textContent = 'Saved ' + saved + ' PNGs to ' + directory.name + '.';
    } catch (error) {
      if (!directory && error.name === 'AbortError') {
        exportStatus.hidden = true;
      } else {
        exportStatus.classList.add('error');
        exportStatus.textContent = 'Saved ' + saved + ' of ' + images.length + ' PNGs. Download the remaining files below.';
        showImageDownloads(images.slice(saved));
      }
    } finally {
      setExportRunning(false);
    }
  });

  exportAllPdf.addEventListener('click', () => {
    if (!exportAllPdf.disabled) return downloadPdf(pageOrder.filter(index => pages[index].confirmed));
  });
  exportPagePdf.addEventListener('click', () => {
    if (!exportPagePdf.disabled) return downloadPdf([active]);
  });

  async function enhancePageScan(index, scanUrl, source = null) {
    const page = pages[index];
    const batch = enhancementBatch;
    enhancingIndex = index;
    page.enhanceError = '';
    renderGallery();
    try {
      if (!page.enhanceUrl) throw new Error('Apply corners again to prepare this page for enhancement.');
      const options = {method: 'POST'};
      if (source) {
        options.headers = {'Content-Type': 'application/json'};
        options.body = JSON.stringify({source});
      }
      const response = await fetch(page.enhanceUrl, options);
      const result = response.headers.get('Content-Type')?.includes('application/json') ? await response.json() : {};
      if (!response.ok || !result.scan_modes?.colour) throw new Error(result.error || 'Could not enhance this page.');
      if (!page.confirmed || page.scan_url !== scanUrl || !pageOrder.includes(index)) return false;
      const passes = source ? (page.enhancement.passes || 1) + 1 : 1;
      page.enhancement = {scanUrl, modes: result.scan_modes, passes};
      if (enhancementBatch === batch) setScanView(page, 'enhanced');
      return true;
    } catch (error) {
      if (page.confirmed && page.scan_url === scanUrl) page.enhanceError = error.message;
      return false;
    } finally {
      enhancingIndex = -1;
      updateSidebar(index);
      saveWorkspace();
      if (index === active) {
        renderPreview();
        renderFeedback();
      }
      renderGallery();
    }
  }

  enhance.addEventListener('click', async () => {
    if (enhance.disabled) return;
    const batch = pageOrder.filter(index => pages[index].confirmed).map(index => ({index, scanUrl: pages[index].scan_url}));
    if (!batch.length) return;
    enhancementBatch = batch;
    const pending = batch.filter(({index}) => !enhancedModes(pages[index]));
    enhancementRunning = pending.length > 0;
    updateProgress();
    const first = (pending[0] || batch[0]).index;
    setScanView(pages[first], enhancedModes(pages[first]) ? 'enhanced' : 'corrected');
    selectPage(first);
    stageHeading.focus();
    let completed = batch.length - pending.length;
    try {
      for (const {index, scanUrl} of pending) {
        if (enhancementBatch !== batch) break;
        if (!pageOrder.includes(index)) continue;
        stageSummary.textContent = 'Enhancing ' + pageLabel(pages[index]) + ' · ' + completed + ' of ' + batch.length + ' ready';
        if (await enhancePageScan(index, scanUrl)) completed++;
      }
    } finally {
      enhancementRunning = false;
      if (enhancementBatch === batch) {
        const current = pageOrder.filter(index => pages[index].confirmed);
        const ready = current.filter(index => enhancedModes(pages[index])).length;
        stageSummary.textContent = ready + ' of ' + current.length + ' pages enhanced.'
          + (ready < current.length ? ' Select Enhance Documents to retry the remaining pages.' : ' Select the pages you want to enhance again.');
      }
      updateProgress();
    }
  });

  deselectAll.addEventListener('click', () => {
    enhancementSelection.clear();
    renderGallery();
  });

  enhanceSelected.addEventListener('click', async () => {
    if (enhanceSelected.disabled) return;
    const selected = pageOrder.filter(index => enhancementSelection.has(index) && enhancedModes(pages[index]));
    if (!selected.length) return;
    const batch = enhancementBatch;
    enhancementRunning = true;
    updateProgress();
    let completed = 0;
    let failed = 0;
    try {
      for (const index of selected) {
        if (enhancementBatch !== batch) break;
        if (!pageOrder.includes(index)) continue;
        const page = pages[index];
        const source = enhancedModes(page)?.colour?.split('/').pop();
        if (!source) continue;
        stageSummary.textContent = 'Enhancing ' + (completed + failed + 1) + ' of ' + selected.length + ' · ' + pageLabel(page);
        if (await enhancePageScan(index, page.scan_url, source)) completed++;
        else if (pageOrder.includes(index)) failed++;
      }
    } finally {
      enhancementRunning = false;
      if (enhancementBatch === batch) {
        stageSummary.textContent = completed + ' of ' + selected.length + ' selected pages enhanced again.'
          + (failed ? ' ' + failed + ' failed.' : '');
      }
      updateProgress();
    }
  });

  function closeGallery(view) {
    enhancementBatch = null;
    const page = pages[active];
    if (page?.scan_url) {
      setScanView(page, view);
      renderPreview();
      renderFeedback();
    }
    updateProgress();
    saveWorkspace();
  }

  compareSelected.addEventListener('click', () => {
    if (compareSelected.disabled) return;
    closeGallery('enhanced');
    showEnhanced.focus();
  });
  back.addEventListener('click', () => {
    closeGallery('corrected');
    (enhance.disabled ? showCorrected : enhance).focus();
  });
  if (pages.length) selectPage(Math.max(0, pages.findIndex(page => !page.error)));
  else {
    const saved = restoreWorkspace();
    if (saved?.items.length) appendPages(saved.items, saved.active ?? -1);
    else updateProgress();
  }
  window.addEventListener('pagehide', saveWorkspace);
  return appendPages;
}

setupImports(setupWorkspace());
