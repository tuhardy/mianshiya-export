// ==UserScript==
// @name         面试鸭题目一键导出 Markdown
// @namespace    local.mianshiya.export
// @version      1.5
// @description  浏览题目时点右下角按钮，导出 zip（Markdown + 原格式图片 + 标记文件），配合 organize.py 自动解压归档
// @match        https://www.mianshiya.com/*
// @grant        GM_xmlhttpRequest
// @connect      pic.code-nav.cn
// @connect      www.mianshiya.com
// @connect      *
// @run-at       document-idle
// ==/UserScript==

(function () {
  'use strict';

  // ---------- 迷你 zip 打包器（STORE 不压缩，图片本身已压缩，无外部依赖） ----------
  const CRC_TABLE = (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
      t[n] = c;
    }
    return t;
  })();
  function crc32(u8) {
    let c = 0xFFFFFFFF;
    for (let i = 0; i < u8.length; i++) c = CRC_TABLE[(c ^ u8[i]) & 0xFF] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }
  function makeZip(files) { // files: [{name, data:Uint8Array}]
    const enc = new TextEncoder();
    const parts = [], central = [];
    let offset = 0;
    for (const f of files) {
      const name = enc.encode(f.name), data = f.data, crc = crc32(data);
      const lh = new DataView(new ArrayBuffer(30));
      lh.setUint32(0, 0x04034b50, true);
      lh.setUint16(4, 20, true);
      lh.setUint16(6, 0x0800, true); // UTF-8 文件名
      lh.setUint16(8, 0, true);      // STORE
      lh.setUint32(14, crc, true);
      lh.setUint32(18, data.length, true);
      lh.setUint32(22, data.length, true);
      lh.setUint16(26, name.length, true);
      parts.push(new Uint8Array(lh.buffer), name, data);
      const ch = new DataView(new ArrayBuffer(46));
      ch.setUint32(0, 0x02014b50, true);
      ch.setUint16(4, 20, true);
      ch.setUint16(6, 20, true);
      ch.setUint16(8, 0x0800, true);
      ch.setUint32(16, crc, true);
      ch.setUint32(20, data.length, true);
      ch.setUint32(24, data.length, true);
      ch.setUint16(28, name.length, true);
      ch.setUint32(42, offset, true);
      central.push(new Uint8Array(ch.buffer), name);
      offset += 30 + name.length + data.length;
    }
    let csize = 0;
    central.forEach(p => csize += p.length);
    const eo = new DataView(new ArrayBuffer(22));
    eo.setUint32(0, 0x06054b50, true);
    eo.setUint16(8, files.length, true);
    eo.setUint16(10, files.length, true);
    eo.setUint32(12, csize, true);
    eo.setUint32(16, offset, true);
    return new Blob([...parts, ...central, new Uint8Array(eo.buffer)], { type: 'application/zip' });
  }

  // ---------- DOM -> Markdown，图片改为相对路径并收集 ----------
  function makeWalker(images) {
    const seen = new Map();
    function walk(n) {
      if (n.nodeType === 3) return n.textContent.replace(/\s+/g, ' ');
      if (n.nodeType !== 1) return '';
      const t = n.tagName;
      if (t === 'PRE') {
        const code = n.querySelector('code') || n;
        const m = (code.className || '').match(/language-([\w+-]+)/);
        const lang = m ? m[1] : '';
        return '\n\n```' + lang + '\n' + code.textContent.replace(/\n+$/, '') + '\n```\n\n';
      }
      const kids = () => Array.from(n.childNodes).map(walk).join('');
      if (/^H[1-6]$/.test(t)) return '\n\n' + '#'.repeat(+t[1]) + ' ' + kids().trim() + '\n\n';
      switch (t) {
        case 'P': return '\n\n' + kids() + '\n\n';
        case 'UL': case 'OL': {
          let i = 0;
          const items = Array.from(n.children).filter(c => c.tagName === 'LI').map(li => {
            i++;
            const mark = t === 'OL' ? i + '. ' : '- ';
            return mark + Array.from(li.childNodes).map(walk).join('').trim();
          });
          return '\n' + items.join('\n') + '\n';
        }
        case 'STRONG': case 'B': return '**' + kids() + '**';
        case 'EM': case 'I': return '*' + kids() + '*';
        case 'CODE': return '`' + n.textContent + '`';
        case 'A': return '[' + kids() + '](' + (n.getAttribute('href') || '') + ')';
        case 'IMG': {
          const src = n.getAttribute('src') || '';
          const alt = n.getAttribute('alt') || '';
          if (!/^https?:/.test(src)) return '';
          let name = seen.get(src);
          if (!name) {
            let base = decodeURIComponent(src.split('?')[0].split('/').pop() || 'image');
            base = base.replace(/[\\/:*?"<>|]/g, '_').slice(0, 60) || 'image';
            if (!/\.\w{2,5}$/.test(base)) base += '.png';
            name = seen.size + '_' + base;
            seen.set(src, name);
            images.push({ url: src, name });
          }
          return '\n\n![' + alt + '](images/' + name + ')\n\n';
        }
        case 'BR': return '\n';
        case 'HR': return '\n\n---\n\n';
        case 'BLOCKQUOTE': return '\n\n> ' + kids().trim() + '\n\n';
        case 'SCRIPT': case 'STYLE': case 'SVG': case 'BUTTON': return '';
        default: return kids();
      }
    }
    return walk;
  }

  function pickAnswerRoot() {
    let best = null;
    document.querySelectorAll('.markdown-body').forEach(el => {
      if (!best || el.textContent.length > best.textContent.length) best = el;
    });
    return best;
  }

  // ---------- 图片下载（GM 请求 + 10 秒硬超时，绝不悬挂） ----------
  function fetchBlob(url) {
    const req = new Promise(resolve => {
      try {
        GM_xmlhttpRequest({
          method: 'GET', url, responseType: 'blob', timeout: 10000,
          onload: r => resolve(r.response || null),
          onerror: () => resolve(null),
          ontimeout: () => resolve(null),
          onabort: () => resolve(null)
        });
      } catch (e) { resolve(null); }
    });
    const guard = new Promise(resolve => setTimeout(() => resolve(null), 12000));
    return Promise.race([req, guard]);
  }

  // ---------- 导出 ----------
  async function exportMD(btn) {
    const root = pickAnswerRoot();
    if (!root || root.textContent.trim().length < 20) {
      alert('没找到答案内容：请等页面加载完、答案处于显示状态再试。');
      return;
    }
    const h1 = document.querySelector('#question-main h1') || document.querySelector('h1');
    const title = (h1 ? h1.textContent : document.title.split(' - ')[0]).trim();
    const safeTitle = title.replace(/[\\/:*?"<>|]/g, '_').slice(0, 80);
    btn.disabled = true;
    try {
      const node = root.cloneNode(true);
      node.querySelectorAll('.code-block-extension-header, script, style, button, svg')
        .forEach(e => e.remove());
      const images = [];
      let md = makeWalker(images)(node)
        .replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();

      const files = [];
      let failed = 0;
      for (let i = 0; i < images.length; i++) {
        btn.textContent = '图片 ' + (i + 1) + '/' + images.length;
        const img = images[i];
        const blob = await fetchBlob(img.url);
        if (blob && blob.size) {
          files.push({ name: 'images/' + img.name, data: new Uint8Array(await blob.arrayBuffer()) });
        } else {
          md = md.split('(images/' + img.name + ')').join('(' + img.url + ')');
          failed++;
        }
      }
      btn.textContent = '打包中…';
      files.push({
        name: 'export-info.json',
        data: new TextEncoder().encode(JSON.stringify({
          tool: 'mianshiya-export', title, url: location.href,
          exportedAt: new Date().toISOString()
        }, null, 2))
      });
      files.push({ name: safeTitle + '.md', data: new TextEncoder().encode('# ' + title + '\n\n' + md) });
      const blob = makeZip(files);
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = safeTitle + '.zip';
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      btn.textContent = failed ? '完成(图片失败' + failed + ')' : '已导出 ✓';
    } catch (e) {
      alert('导出失败: ' + (e && e.message || e));
      btn.textContent = '导出失败';
    } finally {
      setTimeout(() => { btn.disabled = false; btn.textContent = '导出MD'; }, 2500);
    }
  }

  // ---------- 悬浮按钮 ----------
  const btn = document.createElement('button');
  btn.textContent = '导出MD';
  btn.style.cssText = 'position:fixed;right:24px;bottom:320px;z-index:99999;' +
    'padding:10px 14px;border:none;border-radius:20px;background:#1677ff;color:#fff;' +
    'font-size:14px;cursor:pointer;box-shadow:0 4px 12px rgba(0,0,0,.2);';
  btn.onclick = () => exportMD(btn);
  document.body.appendChild(btn);
})();