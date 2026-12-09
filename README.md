# mianshiya-export

把[面试鸭](https://www.mianshiya.com)题目一键导出为离线 Markdown 笔记的小工具。仅供个人学习备份自己有权访问的内容，请遵守网站用户协议，**不要用于批量爬取**。

## 油猴脚本（推荐）

`mianshiya-export.user.js`

1. 浏览器安装 [Tampermonkey](https://www.tampermonkey.net/) 扩展；
2. Tampermonkey → 添加新脚本 → 粘贴 `mianshiya-export.user.js` 全部内容 → 保存；
3. 打开任意题目页，点右下角**导出MD**按钮；
4. 下载得到 zip，**完整解压**后目录结构如下，用 Typora / Obsidian / VS Code 打开 `.md` 即可（离线可看）：

```
题目文件夹/
├─ 题目标题.md
└─ images/
   └─ 0_xxx.webp
```

特性：

- 从页面渲染内容还原 Markdown（标题、列表、加粗、代码块含语言标注）；
- 图片自动下载为本地文件，相对路径引用；下载失败（10 秒超时）自动回退原外链；
- 内置 zip 打包器，无外部 CDN 依赖；
- zip 内含 `export-info.json` 标记（标题、来源网址、导出时间），供自动整理脚本识别；
- 看一页导一页，请求节奏与正常浏览一致。

## 自动整理（推荐搭配）

`organize.py` + `organize.bat`：监视下载文件夹，发现本项目导出的 zip 自动解压到统一笔记目录，原 zip 归档到 `_mianshiya_zips/`。只认带标记的 zip（旧版 zip 按结构兼容识别），不会误解压其他压缩包。

```powershell
py -I organize.py            # 首次运行询问两个文件夹, 之后常驻监视
py -I organize.py --config   # 重新选择文件夹
py -I organize.py --watch "D:/下载" --dest "D:/面试笔记"   # 直接指定
py -I organize.py --once     # 只处理当前已有 zip 后退出
```

或直接双击 `organize.bat`。配置存于脚本旁 `config.json`，也可手动编辑。
解压结果：`笔记目录/<题目标题>/<题目>.md + images/`，重名覆盖（便于更新笔记）。

## Python 备用脚本

`export_md.py`：批量转换已保存的网页 HTML（Ctrl+S 或 view-source 保存均可）。

```powershell
py -I export_md.py <保存网页的文件夹或单个html文件> [输出文件夹]
```

- 优先提取 Next.js 内嵌的原始 Markdown 数据，并校验标题防止 SPA 切题后数据错位；
- 校验不通过时自动回退：解析渲染后的 HTML 转 Markdown；
- 纯标准库，无第三方依赖，不发起网络请求。

`test_export.py` 为自测：`py -I test_export.py`。

> Windows 注意：若 `python` 命令无输出（微软商店占位别名），请改用 `py`。