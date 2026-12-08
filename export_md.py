# -*- coding: utf-8 -*-
"""
把面试鸭（Next.js）保存下来的网页 HTML 批量转成 Markdown。
只处理你本地已保存的 .html 文件，不发起任何网络请求。

用法:
    python -I export_md.py <保存网页的文件夹或单个html文件> [输出文件夹]

默认输出到输入目录下的 exported_md 子文件夹。

两条提取路径:
1. 优先取页面内嵌的原始 Markdown 数据（view-source 保存的文件最干净），
   并校验数据块标题与页面 h1 一致，防止 SPA 切题后数据错位。
2. 校验不通过时，从渲染好的 <div class="markdown-body"> HTML 转 Markdown，
   因此普通 Ctrl+S 保存的页面也能用。
"""
import html as html_mod
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

PUSH_RE = re.compile(r'self\.__next_f\.push\(\[1,\s*("(?:[^"\\]|\\.)*")\s*\]\)', re.S)
H1_RE = re.compile(r'<h1[^>]*>(.*?)</h1>', re.S)
TITLE_RE = re.compile(r'<title>(.*?)</title>', re.S)
TAG_RE = re.compile(r'<[^>]+>')
VOID = {'img', 'br', 'hr', 'meta', 'link', 'input', 'source', 'wbr'}


def page_title(html: str) -> str:
    m = H1_RE.search(html) or TITLE_RE.search(html)
    if not m:
        return 'untitled'
    t = html_mod.unescape(TAG_RE.sub('', m.group(1))).strip()
    return t.split(' - ')[0].strip() or 'untitled'


def flight_chunks(html: str):
    """解码所有 __next_f 数据段并按顺序拼接, 返回完整流文本。"""
    parts = []
    for m in PUSH_RE.finditer(html):
        try:
            parts.append(json.loads(m.group(1)))
        except json.JSONDecodeError:
            continue
    return ''.join(parts)


def chunk_text(full: str, rid: str):
    """按行 id 取 T 块内容, T 后的十六进制数是 UTF-8 字节长度。"""
    head = re.search(r'(?:^|\n)' + rid + r':T([0-9a-f]+),', full)
    if not head:
        head = re.search(r'(?<![0-9a-f])' + rid + r':T([0-9a-f]+),', full)
    if not head:
        return None
    nbytes = int(head.group(1), 16)
    start = head.end()
    byte_off = len(full[:start].encode('utf-8'))
    return full.encode('utf-8')[byte_off:byte_off + nbytes].decode('utf-8', errors='replace')


def flight_answer(html: str, title: str):
    """取与页面标题一致的答案数据块; 不一致返回 None（SPA 切题后数据错位）。"""
    full = flight_chunks(html)
    if not full:
        return None
    for ref in re.finditer(r'"content":"\$([0-9a-f]+)"', full):
        # 向前找最近的 "title":"..."，应等于当前页面标题
        tpos = full.rfind('"title":"', 0, ref.start())
        if tpos < 0:
            continue
        tm = re.match(r'"title":"((?:[^"\\]|\\.)*)"', full[tpos:])
        if not tm:
            continue
        try:
            ref_title = json.loads('"' + tm.group(1) + '"')
        except json.JSONDecodeError:
            continue
        if ref_title.strip() != title.strip():
            continue
        text = chunk_text(full, ref.group(1))
        if text:
            return text
    return None


class MDConverter(HTMLParser):
    """把渲染后的 markdown-body 区域转回 Markdown（纯标准库）。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.regions = []
        self.depth = 0          # markdown-body 内 div 嵌套深度, 0=不在区域内
        self.out = None
        self.skip = 0           # 跳过的子树深度（代码块头部/脚本/隐藏元素等）
        self.in_pre = False
        self.pre_lang = ''
        self.pre_buf = []
        self.lists = []         # [['ul',None] | ['ol',计数]]
        self.href = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get('class', '') or ''
        if self.skip:
            if tag not in VOID:
                self.skip += 1
            return
        if (tag in ('script', 'style', 'svg', 'button', 'template', 'noscript')
                or 'code-block-extension-header' in cls
                or 'hidden' in a):
            if tag not in VOID:
                self.skip = 1
            return
        if tag == 'div' and 'markdown-body' in cls.split() and not self.depth:
            self.depth = 1
            self.out = []
            return
        if not self.depth:
            return
        if tag == 'div':
            self.depth += 1
        elif self.in_pre:
            if tag == 'code':
                m = re.search(r'language-([\w+-]+)', cls)
                if m:
                    self.pre_lang = m.group(1)
        elif tag == 'pre':
            self.in_pre = True
            self.pre_lang = ''
            self.pre_buf = []
        elif tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            self.out.append('\n\n' + '#' * int(tag[1]) + ' ')
        elif tag == 'p':
            self.out.append('\n\n')
        elif tag in ('ul', 'ol'):
            self.lists.append([tag, 0])
            self.out.append('\n')
        elif tag == 'li':
            indent = '  ' * max(len(self.lists) - 1, 0)
            if self.lists and self.lists[-1][0] == 'ol':
                self.lists[-1][1] += 1
                self.out.append('\n' + indent + f'{self.lists[-1][1]}. ')
            else:
                self.out.append('\n' + indent + '- ')
        elif tag == 'code':
            self.out.append('`')
        elif tag in ('strong', 'b'):
            self.out.append('**')
        elif tag in ('em', 'i'):
            self.out.append('*')
        elif tag == 'blockquote':
            self.out.append('\n\n> ')
        elif tag == 'img':
            self.out.append(f"![{a.get('alt', '')}]({a.get('src', '')})")
        elif tag == 'a':
            self.href = a.get('href', '')
            self.out.append('[')
        elif tag == 'br':
            self.out.append('\n')
        elif tag == 'hr':
            self.out.append('\n\n---\n\n')

    def handle_endtag(self, tag):
        if self.skip:
            if tag not in VOID:
                self.skip -= 1
            return
        if not self.depth:
            return
        if self.in_pre:
            if tag == 'pre':
                code = ''.join(self.pre_buf).strip('\n')
                self.out.append('\n\n```' + self.pre_lang + '\n' + code + '\n```\n\n')
                self.in_pre = False
            return
        if tag == 'div':
            self.depth -= 1
            if self.depth == 0:
                self.regions.append(''.join(self.out))
                self.out = None
        elif tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p'):
            self.out.append('\n\n')
        elif tag in ('ul', 'ol'):
            if self.lists:
                self.lists.pop()
            self.out.append('\n')
        elif tag == 'code':
            self.out.append('`')
        elif tag in ('strong', 'b'):
            self.out.append('**')
        elif tag in ('em', 'i'):
            self.out.append('*')
        elif tag == 'a':
            self.out.append(f']({self.href or ""})')
            self.href = None

    def handle_data(self, data):
        if self.skip:
            return
        if self.in_pre:
            self.pre_buf.append(data)
        elif self.out is not None:
            self.out.append(re.sub(r'\s+', ' ', data))


def rendered_answer(html: str):
    conv = MDConverter()
    try:
        conv.feed(html)
    except Exception:
        pass
    best = ''
    for r in conv.regions:
        r = re.sub(r'[ \t]+\n', '\n', r)
        r = re.sub(r'\n{3,}', '\n\n', r).strip()
        if len(r) > len(best):
            best = r
    return best or None


def extract(html: str):
    title = page_title(html)
    content = flight_answer(html, title)
    if not content:
        content = rendered_answer(html)
    return title, content


def safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', '_', name)[:80].strip() or 'untitled'


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    src = Path(sys.argv[1])
    files = [src] if src.is_file() else sorted(
        p for p in src.iterdir() if p.suffix.lower() in ('.html', '.htm'))
    if not files:
        print('没有找到 .html 文件:', src)
        sys.exit(1)
    out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else (
        src.parent if src.is_file() else src) / 'exported_md'
    out_dir.mkdir(parents=True, exist_ok=True)

    ok = fail = 0
    for f in files:
        html = f.read_text(encoding='utf-8', errors='replace')
        title, content = extract(html)
        if not content:
            print('[跳过] 未找到答案:', f.name)
            fail += 1
            continue
        out = out_dir / (safe_name(title) + '.md')
        out.write_text('# ' + title + '\n\n' + content, encoding='utf-8')
        print('[完成]', out.name)
        ok += 1
    print(f'\n共 {len(files)} 个文件: 成功 {ok}, 跳过 {fail}')
    print('输出目录:', out_dir)


if __name__ == '__main__':
    main()