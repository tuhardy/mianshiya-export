# -*- coding: utf-8 -*-
"""自测 export_md: 1) flight 数据路径 2) 标题不一致时回退渲染 HTML 路径。
运行: python -I test_export.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_md import extract

# --- 用例 1: flight 数据与标题一致（view-source 保存的情形） ---
md = "## 回答重点\n\n测试 **加粗** 与代码:\n\n```java\nint a = 1; // <标签> & 符号\n```\n"
ref_payload = '1c:[{"title":"测试题目","bestQuestionAnswer":{"content":"$4a"}}]\n'
md_payload = '4a:T%x,%s' % (len(md.encode('utf-8')), md)
html1 = (
    '<html><head><title>测试题目 - 面试鸭</title></head><body>'
    '<h1 class="x">测试题目</h1>'
    '<script>self.__next_f.push([1,' + json.dumps(ref_payload, ensure_ascii=False) + '])</script>'
    '<script>self.__next_f.push([1,' + json.dumps(md_payload, ensure_ascii=False) + '])</script>'
    '</body></html>'
)
title, content = extract(html1)
assert title == '测试题目', title
assert content == md, repr(content)
print('用例1 通过 ✓ flight 数据提取')

# --- 用例 2: flight 是别的题（SPA 切题后 Ctrl+S），应回退到渲染 HTML ---
wrong_md = "## 回答重点\n\n这是另一道题的答案。\n"
ref2 = '1c:[{"title":"别的题目","bestQuestionAnswer":{"content":"$4a"}}]\n'
md2 = '4a:T%x,%s' % (len(wrong_md.encode('utf-8')), wrong_md)
rendered = (
    '<div class="markdown-body"><h2>回答重点</h2>\n'
    '<p>统计接口调用次数，用 <strong>内存计数</strong>。</p>\n'
    '<ul>\n<li>ConcurrentHashMap 存计数</li>\n<li>AOP 拦截</li>\n</ul>\n'
    '<pre><div class="code-block-extension-header"><div>▼</div>'
    '<span class="code-block-extension-lang">java</span>'
    '<div class="code-block-extension-copyCodeBtn">复制代码</div></div>'
    '<code class="language-java"><span class="mention-user-text">@Aspect</span>\n'
    'int a = 1; // &#x3C; 转义 &amp; 符号\n</code></pre>\n'
    '<p>结尾。</p></div>'
)
html2 = (
    '<html><head><title>当前题目 - 面试鸭</title></head><body>'
    '<h1 class="x">当前题目</h1>'
    '<div class="markdown-body"></div>'
    + rendered +
    '<script>self.__next_f.push([1,' + json.dumps(ref2, ensure_ascii=False) + '])</script>'
    '<script>self.__next_f.push([1,' + json.dumps(md2, ensure_ascii=False) + '])</script>'
    '</body></html>'
)
title, content = extract(html2)
assert title == '当前题目', title
assert content and '另一道题' not in content, repr(content)
assert '## 回答重点' in content
assert '**内存计数**' in content
assert '- ConcurrentHashMap 存计数' in content
assert '```java' in content and '@Aspect' in content
assert '复制代码' not in content and '▼' not in content
assert '< 转义 & 符号' in content
print('用例2 通过 ✓ 渲染 HTML 回退转换')
print('\n全部自测通过 ✓')