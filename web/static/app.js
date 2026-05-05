// Non-reactive internals (Alpine 3 ignores properties starting with _)
let _chatWs = null;
let _ansiUp = null;
let _chatWsReady = false;

function app() {
  return {
    tab: 'workbench',
    debugMode: false,
    debugCollapsed: false,
    debugEvents: [],
    paperIds: [],
    papersFilter: '',
    modelStatus: { state: 'loading', message: '' },
    terminalStatus: null,
    ing: {
      file: null,
      paper_id: '',
      multimodal: false,
      use_caption_model: false,
      overwrite: false,
      loading: false,
      dragging: false,
      events: [],
      step_num: 0,
      result: null,
    },

    // ── Workbench ──────────────────────────────────────────────────
    wb: {
      // Single persistent doc
      docContent: '',
      docDirty: false,
      docPreview: false,
      docSaving: false,
      docWordCount: 0,
      docSavedAt: '',
      docLines: [''],
      docOutline: [],
      activeHeadingId: null,
      cursorLine: 1,
      selectionText: '',
      selectionLabel: '',
      terminalExpanded: false,

      // Chat
      chatInput: '',
      messages: [],         // [{id, role:'user'|'assistant', text, html}]
      currentMsgId: null,   // assistant message currently receiving PTY output
      streaming: false,     // shows streaming cursor indicator
    },

    evidenceBundles: [],

    resultModal: {
      open: false,
      title: '',
      rank: null,
      result: null,
      renderedHtml: null,
      renderFailed: false,
    },

    imageModal: {
      open: false,
      title: '',
      index: null,
      zoom: 1,
      image: null,
    },

    async init() {
      await this.loadPapers();
      this._pollStatus();
      await this.initWorkbench();
      this.$nextTick(() => this.initChat());
    },

    async _pollStatus() {
      while (true) {
        try {
          const resp = await fetch('/api/status');
          const data = await resp.json();
          this.modelStatus = data;
          this.terminalStatus = data.terminal || null;
        } catch (e) {
          // 服务尚未就绪，继续等待
        }
        await new Promise((r) => setTimeout(r, 2500));
      }
    },

    terminalStatusEntries() {
      const terminal = this.terminalStatus || {};
      return ['claude_cli', 'pty', 'mcp', 'workspace', 'python_env', 'claude_md']
        .map((key) => terminal[key])
        .filter(Boolean);
    },

    currentTabLabel() {
      return {
        workbench: 'Workbench',
        papers: 'Papers',
        ingest: 'Ingest mode',
      }[this.tab] || 'Workspace';
    },

    currentTabTitle() {
      return {
        workbench: '协作写作工作台',
        papers: '已索引论文列表',
        ingest: '上传论文源文件，建立本机知识库索引',
      }[this.tab] || 'PaperCraft workspace';
    },

    hasOpenOverlay() {
      return this.resultModal.open || this.imageModal.open;
    },

    formatScore(score, digits = 3) {
      if (score == null || Number.isNaN(Number(score))) return '';
      return Number(score).toFixed(digits);
    },

    primaryResultScore(result) {
      if (!result) return null;
      if (result.modality !== 'figure' && result.rerank_score != null) {
        return Number(result.rerank_score);
      }
      if (result.score != null) {
        return Number(result.score);
      }
      return null;
    },

    primaryResultScoreLabel(result) {
      if (!result) return 'score';
      if (result.modality !== 'figure' && result.rerank_score != null) {
        return 'rerank';
      }
      return 'score';
    },

    resultKey(result, fallback = '') {
      if (!result) return `result:${fallback}`;
      const stable = [
        result.chunk_id,
        result.figure_id,
        result.paper_id,
        result.page,
        result.modality,
        result.source_query,
        result.image_url,
        result.image_path,
        result.caption,
        result.content,
      ]
        .map((part) => String(part || '').trim())
        .filter((part) => part.length > 0)
        .join('|');
      return stable ? `result:${stable}` : `result:${fallback}`;
    },

    filteredPaperIds() {
      const keyword = this.papersFilter.trim().toLowerCase();
      if (!keyword) return this.paperIds;
      return this.paperIds.filter((pid) => String(pid || '').toLowerCase().includes(keyword));
    },

    openResultModal(result, options = {}) {
      this.resultModal.open = true;
      this.resultModal.title = options.title || 'Result Detail';
      this.resultModal.rank = options.rank ?? null;
      this.resultModal.result = result ? { ...result } : null;
      this.resultModal.renderedHtml = null;
      this.resultModal.renderFailed = false;

      if (result && result.modality === 'equation') {
        try {
          const raw = String(result.content || result.caption || '').trim();
          if (!raw) {
            this.resultModal.renderFailed = true;
            return;
          }

          if (typeof katex !== 'undefined') {
            const el = document.createElement('div');
            katex.render(raw, el, {
              displayMode: true,
              throwOnError: true,
            });
            this.resultModal.renderedHtml = el.innerHTML;
            return;
          }

          this.resultModal.renderFailed = true;
        } catch (_) {
          this.resultModal.renderFailed = true;
        }
      }
    },

    closeResultModal() {
      this.resultModal.open = false;
      this.resultModal.title = '';
      this.resultModal.rank = null;
      this.resultModal.result = null;
      this.resultModal.renderedHtml = null;
      this.resultModal.renderFailed = false;
    },

    openImageModal(image, options = {}) {
      this.imageModal.open = true;
      this.imageModal.title = options.title || 'Image Viewer';
      this.imageModal.index = options.index ?? null;
      this.imageModal.zoom = 1;
      this.imageModal.image = image ? { ...image } : null;
    },

    closeImageModal() {
      this.imageModal.open = false;
      this.imageModal.title = '';
      this.imageModal.index = null;
      this.imageModal.zoom = 1;
      this.imageModal.image = null;
    },

    closeOverlays() {
      this.closeResultModal();
      this.closeImageModal();
    },

    zoomImage(delta) {
      const next = this.imageModal.zoom + delta;
      this.imageModal.zoom = Math.min(4, Math.max(0.5, Number(next.toFixed(2))));
    },

    resetImageZoom() {
      this.imageModal.zoom = 1;
    },

    toggleImageZoom() {
      this.imageModal.zoom = this.imageModal.zoom > 1 ? 1 : 2;
    },

    toggleDebugMode() {
      this.debugMode = !this.debugMode;
      if (this.debugMode) {
        this.debugCollapsed = false;
      }
    },

    async loadPapers() {
      try {
        const resp = await fetch('/api/papers');
        const data = await resp.json();
        this.paperIds = (data.paper_ids || []).sort((a, b) => a.localeCompare(b, 'en', { numeric: true }));
      } catch (e) {
        console.error('loadPapers error:', e);
      }
    },

    async switchTab(t) {
      this.tab = t;
      if (t === 'papers' || t === 'ingest') {
        await this.loadPapers();
      }
    },

    // ── Workbench: Resource Loading ────────────────────────────────

    async initWorkbench() {
      await this.loadDoc();
    },

    async loadDoc() {
      try {
        const resp = await fetch('/api/workspace/doc');
        const data = await resp.json();
        this.wb.docContent = data.content || '';
        this.wb.docDirty = false;
        this.wb.docSavedAt = data.updated_at || '';
        this.refreshDocDerivedState();
        this.$nextTick(() => this.updateDocSelection());
      } catch (e) { console.error('loadDoc error:', e); }
    },

    async saveDoc() {
      if (!this.wb.docDirty) return;
      this.wb.docSaving = true;
      try {
        const resp = await fetch('/api/workspace/doc', {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ content: this.wb.docContent }),
        });
        const data = await resp.json();
        this.wb.docDirty = false;
        this.wb.docWordCount = data.word_count || 0;
        this.wb.docSavedAt = data.updated_at || '';
      } catch (e) { console.error('saveDoc error:', e); }
      finally { this.wb.docSaving = false; }
    },

    onDocInput() {
      this.wb.docDirty = true;
      this.refreshDocDerivedState();
      clearTimeout(this._autoSaveTimer);
      this._autoSaveTimer = setTimeout(() => this.saveDoc(), 2000);
    },

    refreshDocDerivedState() {
      const content = this.wb.docContent || '';
      this.wb.docWordCount = content.trim().split(/\s+/).filter(Boolean).length;
      this.wb.docLines = content.length ? content.split('\n') : [''];
      this.wb.docOutline = this.buildDocOutline(content);
      this.updateDocSelection();
    },

    buildDocOutline(content) {
      const lines = (content || '').split('\n');
      const outline = [];
      lines.forEach((line, index) => {
        const match = /^(#{1,6})\s+(.+?)\s*$/.exec(line);
        if (!match) return;
        const level = match[1].length;
        const title = match[2].trim();
        outline.push({
          id: `line-${index + 1}`,
          level,
          line: index + 1,
          title,
        });
      });
      return outline;
    },

    lineNumberArray() {
      return this.wb.docLines.map((_, index) => index + 1);
    },

    currentHeadingTitle() {
      const current = this.wb.docOutline.find(item => item.id === this.wb.activeHeadingId);
      return current ? current.title : 'Document root';
    },

    formatSavedAt() {
      if (!this.wb.docSavedAt) return '未保存';
      try {
        return new Date(this.wb.docSavedAt).toLocaleString();
      } catch (_) {
        return this.wb.docSavedAt;
      }
    },

    updateDocSelection() {
      const ta = document.getElementById('main-doc-textarea');
      if (!ta) return;
      const start = ta.selectionStart || 0;
      const end = ta.selectionEnd || 0;
      const before = this.wb.docContent.slice(0, start);
      const line = before.split('\n').length;
      this.wb.cursorLine = line;

      const currentHeading = [...this.wb.docOutline]
        .reverse()
        .find(item => item.line <= line);
      this.wb.activeHeadingId = currentHeading ? currentHeading.id : null;

      const selected = this.wb.docContent.slice(start, end).trim();
      this.wb.selectionText = selected;
      if (selected) {
        const preview = selected.replace(/\s+/g, ' ').slice(0, 72);
        this.wb.selectionLabel = `L${line} · ${preview}${selected.length > 72 ? '…' : ''}`;
      } else {
        this.wb.selectionLabel = `L${line} · ${this.currentHeadingTitle()}`;
      }
    },

    jumpToLine(lineNumber) {
      const ta = document.getElementById('main-doc-textarea');
      if (!ta) return;
      const safeLine = Math.max(1, Math.min(lineNumber, this.wb.docLines.length));
      const lines = this.wb.docLines.slice(0, safeLine - 1);
      const pos = lines.length ? lines.join('\n').length + 1 : 0;
      ta.focus();
      ta.setSelectionRange(pos, pos);
      this.updateDocSelection();
      const lineHeight = 29;
      ta.scrollTop = Math.max(0, (safeLine - 2) * lineHeight);
    },

    jumpToHeading(item) {
      if (!item) return;
      this.jumpToLine(item.line);
    },

    sendSelectionToChat() {
      const selected = this.wb.selectionText || '';
      const heading = this.currentHeadingTitle();
      const line = this.wb.cursorLine;
      const payload = selected
        ? `请围绕当前草稿选区协助我。\n\n位置：${heading}，约第 ${line} 行\n选区内容：\n${selected}`
        : `请围绕当前草稿位置协助我。\n\n位置：${heading}，约第 ${line} 行\n当前全文如下：\n${this.wb.docContent}`;
      this.wb.chatInput = payload;
      this.$nextTick(() => {
        const ta = document.getElementById('chat-input');
        if (ta) {
          ta.style.height = 'auto';
          ta.style.height = Math.min(ta.scrollHeight, 160) + 'px';
          ta.focus();
        }
      });
    },

    toggleTerminalExpanded() {
      this.wb.terminalExpanded = !this.wb.terminalExpanded;
    },

    async loadEvidenceBundles() {
      try {
        const resp = await fetch('/api/evidence');
        const data = await resp.json();
        this.evidenceBundles = data.bundles || [];
      } catch (e) { console.error('loadEvidenceBundles error:', e); }
    },

    // ── Chat (PTY wrapper) ─────────────────────────────────────────

    initChat() {
      if (_chatWs) return;

      _ansiUp = new AnsiUp();
      _ansiUp.use_classes = false;

      const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
      const ws = new WebSocket(`${proto}//${location.host}/terminal`);

      ws.onopen = () => {
        _chatWsReady = true;
      };

      ws.onmessage = (e) => {
        const chunk = e.data;
        if (!chunk) return;

        // If no current assistant message, create one (PTY sent initial prompt)
        if (this.wb.currentMsgId === null) {
          const id = `msg-${Date.now()}`;
          this.wb.messages.push({ id, role: 'assistant', text: '' });
          this.wb.currentMsgId = id;
        }

        const msg = this.wb.messages.find(m => m.id === this.wb.currentMsgId);
        if (msg) {
          msg.text += chunk;
          this.wb.streaming = true;
          this._chatScrollBottom();
        }
      };

      ws.onclose = () => {
        _chatWsReady = false;
        this.wb.streaming = false;
        this.wb.currentMsgId = null;
        const id = `msg-${Date.now()}`;
        this.wb.messages.push({
          id,
          role: 'assistant',
          text: '[terminal disconnected — reload to reconnect]',
        });
        this._chatScrollBottom();
      };

      _chatWs = ws;
    },

    chatSend() {
      const text = this.wb.chatInput.trim();
      if (!text) return;
      if (!_chatWs || !_chatWsReady) return;

      // Seal current assistant block
      if (this.wb.currentMsgId !== null) {
        this.wb.currentMsgId = null;
      }
      this.wb.streaming = false;

      // User message
      const userId = `msg-${Date.now()}-u`;
      this.wb.messages.push({
        id: userId,
        role: 'user',
        text: text,
      });

      // Empty assistant message (will receive PTY output)
      const assistantId = `msg-${Date.now()}-a`;
      this.wb.messages.push({ id: assistantId, role: 'assistant', text: '' });
      this.wb.currentMsgId = assistantId;

      // Send to PTY
      _chatWs.send(JSON.stringify({ type: 'input', data: text + '\n' }));

      this.wb.chatInput = '';
      this.$nextTick(() => {
        const ta = document.getElementById('chat-input');
        if (ta) ta.style.height = 'auto';
      });
      this._chatScrollBottom();
    },

    renderAssistantMsg(msg) {
      if (!msg.text) return '';
      // Check if text contains ANSI codes (terminal output)
      const hasAnsi = /\x1b\[[0-9;]*m/.test(msg.text);
      if (hasAnsi) {
        // Terminal output: render with ansi_to_html inside a <pre>
        const html = _ansiUp.ansi_to_html(this._escHtml(msg.text));
        return `<pre style="margin:0;white-space:pre-wrap;word-break:break-word;">${html}</pre>`;
      } else {
        // Markdown: render with marked
        return this.renderMarkdown(msg.text);
      }
    },

    autoResizeTextarea(e) {
      const ta = e.target;
      ta.style.height = 'auto';
      ta.style.height = Math.min(ta.scrollHeight, 160) + 'px';
    },

    _chatScrollBottom() {
      this.$nextTick(() => {
        const el = document.getElementById('chat-messages');
        if (el) el.scrollTop = el.scrollHeight;
      });
    },

    _escHtml(str) {
      return str
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
    },

    handleFileDrop(e) {
      this.ing.dragging = false;
      const file = e.dataTransfer.files[0];
      if (file && this.isSupportedIngestFile(file.name)) {
        this.ing.file = file;
        if (!this.ing.paper_id) {
          this.ing.paper_id = this.paperIdFromFilename(file.name);
        }
      }
    },

    handleFileSelect(e) {
      const file = e.target.files[0];
      if (file) {
        this.ing.file = file;
        if (!this.ing.paper_id) {
          this.ing.paper_id = this.paperIdFromFilename(file.name);
        }
      }
    },

    isSupportedIngestFile(filename) {
      return /\.(pdf|md|tex)$/i.test(String(filename || ''));
    },

    ingestFileType() {
      const filename = this.ing && this.ing.file && this.ing.file.name;
      if (!filename) return '';
      const lower = String(filename).toLowerCase();
      if (lower.endsWith('.pdf')) return 'pdf';
      if (lower.endsWith('.md')) return 'md';
      if (lower.endsWith('.tex')) return 'tex';
      return '';
    },

    paperIdFromFilename(filename) {
      return String(filename || '')
        .replace(/\.(pdf|md|tex)$/i, '')
        .replace(/\s+/g, '_')
        .replace(/[^A-Za-z0-9_-]/g, '');
    },

    async startIngest() {
      if (!this.ing.file || !this.ing.paper_id.trim() || this.ing.loading) return;
      this.ing.loading = true;
      this.ing.events = [];
      this.ing.step_num = 0;
      this.ing.result = null;

      const fd = new FormData();
      fd.append('file', this.ing.file);

      const fileType = this.ingestFileType();
      const isPdf = fileType === 'pdf';
      const params = new URLSearchParams({
        paper_id: this.ing.paper_id.trim(),
        overwrite: this.ing.overwrite,
      });
      if (isPdf) {
        params.set('multimodal', this.ing.multimodal);
        params.set('use_caption_model', this.ing.use_caption_model);
      }
      const endpoint = isPdf ? '/api/ingest' : '/api/ingest-text';

      try {
        const resp = await fetch(`${endpoint}?${params}`, { method: 'POST', body: fd });
        if (!resp.ok) {
          const err = await resp.json();
          const detail = Array.isArray(err.detail)
            ? err.detail.map(d => d.msg || JSON.stringify(d)).join('; ')
            : (err.detail || resp.statusText);
          this.ing.events.push({ type: 'error', _log: '[error] ' + detail });
          return;
        }
        const { job_id } = await resp.json();
        await this._watchIngest(job_id);
      } catch (e) {
        this.ing.events.push({ type: 'error', _log: '[error] ' + e.message });
      } finally {
        this.ing.loading = false;
      }
    },

    async _watchIngest(job_id) {
      const es = new EventSource(`/api/ingest/stream/${job_id}`);
      await new Promise((resolve) => {
        es.onmessage = (e) => {
          const event = JSON.parse(e.data);
          if (event.type === 'heartbeat') return;
          if (event.type === 'progress') {
            const stepNum = parseInt(event.step, 10);
            this.ing.step_num = Math.max(this.ing.step_num, stepNum || 0);
            event._log = `[${event.step}] ${event.message}`;
          } else if (event.type === 'done') {
            this.ing.step_num = 4;
            this.ing.result = event.result;
            event._log = '[done] 入库完成 ✓';
            this.loadPapers();
          } else if (event.type === 'error') {
            event._log = `[error] ${event.message}`;
          } else {
            event._log = JSON.stringify(event);
          }
          this.ing.events.push(event);
          if (event.type === 'done' || event.type === 'error') {
            es.close();
            resolve();
          }
        };
        es.onerror = () => {
          es.close();
          resolve();
        };
      });
    },

    pushDebugEvent(type, data, options = {}) {
      const now = new Date();
      const ts = now.toTimeString().slice(0, 8);
      const isPromptEvent = type === 'debug_llm' || type === 'answer_prompt';
      this.debugEvents.push({
        type,
        label: options.label || '',
        call_id: options.call_id || '',
        _ts: ts,
        _defaultOpen: options.defaultOpen ?? isPromptEvent,
        _data: data,
        ...(isPromptEvent ? { prompt: data.prompt, raw_output: data.raw_output } : {}),
      });
    },

    renderMarkdown(text) {
      if (!text) return '';
      const html = typeof marked === 'undefined' ? text : marked.parse(text);
      if (typeof renderMathInElement === 'undefined') return html;

      try {
        const container = document.createElement('div');
        container.innerHTML = html;
        renderMathInElement(container, {
          delimiters: [
            { left: '$$', right: '$$', display: true },
            { left: '$', right: '$', display: false },
          ],
          throwOnError: false,
        });
        return container.innerHTML;
      } catch (_) {
        return html;
      }
    },

    
  };
}
