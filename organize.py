# -*- coding: utf-8 -*-
"""
面试鸭导出 zip 自动整理器（方案 A）。

监视下载文件夹，发现本项目导出的 zip 就自动解压到统一笔记目录：
    笔记目录/<题目标题>/<题目>.md + images/
解压后原 zip 归档到 下载文件夹/_mianshiya_zips/。

用法:
    py -I organize.py              首次运行会询问两个文件夹, 之后常驻监视
    py -I organize.py --config     重新选择文件夹
    py -I organize.py --watch "D:/下载" --dest "D:/面试笔记"   直接指定并运行
    py -I organize.py --once       只处理当前已有的 zip, 处理完退出
    双击 organize.bat              等价于第一种

配置保存在脚本旁 config.json, 也可直接编辑它改文件夹。
只处理带 export-info.json 标记的 zip（旧版 zip 按结构特征兼容识别），
不会碰你下载的其他压缩包。Ctrl+C 停止。
"""
import json
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CFG_PATH = HERE / 'config.json'
POLL = 2.0
ARCHIVE_DIR_NAME = '_mianshiya_zips'


def safe_name(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', '_', s).strip()[:80] or 'untitled'


def load_cfg():
    if CFG_PATH.exists():
        try:
            return json.loads(CFG_PATH.read_text(encoding='utf-8'))
        except Exception:
            print('[警告] config.json 损坏, 重新配置')
    return None


def save_cfg(cfg):
    CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')


def ask(prompt, default):
    v = input(f'{prompt}\n  [回车用默认: {default}]: ').strip().strip('"')
    return Path(v) if v else Path(default)


def setup(old=None):
    old = old or {}
    print('=== 面试鸭导出自动整理: 文件夹配置 ===')
    watch = ask('1) 监视文件夹(浏览器下载目录)', old.get('watch') or str(Path.home() / 'Downloads'))
    dest = ask('2) 笔记目录(解压目的地)', old.get('dest') or str(Path.home() / '面试笔记'))
    watch.mkdir(parents=True, exist_ok=True)
    dest.mkdir(parents=True, exist_ok=True)
    cfg = {'watch': str(watch), 'dest': str(dest), 'after': old.get('after', 'archive')}
    save_cfg(cfg)
    print(f'[配置已保存] {CFG_PATH}\n')
    return cfg


def is_ours(zf):
    names = zf.namelist()
    if 'export-info.json' in names:
        return True
    root_md = [n for n in names if n.endswith('.md') and '/' not in n]
    rest = [n for n in names if n not in root_md]
    return len(root_md) == 1 and bool(rest) and all(n.startswith('images/') for n in rest)


def title_of(zf):
    names = zf.namelist()
    if 'export-info.json' in names:
        try:
            info = json.loads(zf.read('export-info.json').decode('utf-8'))
            if info.get('title'):
                return info['title']
        except Exception:
            pass
    for n in names:
        if n.endswith('.md') and '/' not in n:
            return n[:-3]
    return 'untitled'


def process(zip_path: Path, cfg) -> bool:
    with zipfile.ZipFile(zip_path) as zf:
        if not is_ours(zf):
            return False
        title = title_of(zf)
        target = Path(cfg['dest']) / safe_name(title)
        target.mkdir(parents=True, exist_ok=True)
        zf.extractall(target)
    after = cfg.get('after', 'archive')
    if after == 'delete':
        zip_path.unlink(missing_ok=True)
    elif after == 'archive':
        arc = Path(cfg['watch']) / ARCHIVE_DIR_NAME
        arc.mkdir(parents=True, exist_ok=True)
        dst = arc / zip_path.name
        if dst.exists():
            dst = arc / (zip_path.stem + '_' + time.strftime('%H%M%S') + zip_path.suffix)
        shutil.move(str(zip_path), str(dst))
    print(f'[{time.strftime("%H:%M:%S")}] 已整理: {title}  ->  {target}')
    return True


def scan(watch: Path, cfg, pending: dict, ignored: dict, bad: set):
    for p in sorted(watch.glob('*.zip')):
        try:
            st = p.stat()
        except OSError:
            continue
        key = (st.st_size, st.st_mtime_ns)
        if p in bad or ignored.get(p) == key:
            continue
        if pending.get(p) != key:
            pending[p] = key  # 第一次见/还在写入, 等下一轮确认稳定
            continue
        pending.pop(p, None)
        try:
            if not process(p, cfg):
                ignored[p] = key  # 不是本项目的 zip, 不再碰
        except zipfile.BadZipFile:
            bad.add(p)
            print(f'[警告] 损坏的 zip, 跳过: {p.name}')
        except Exception as e:
            bad.add(p)
            print(f'[错误] 处理失败 {p.name}: {e}')


def parse_flags(args):
    cfg = load_cfg()
    reconfig = '--config' in args
    once = '--once' in args
    overrides = {}
    for flag in ('--watch', '--dest'):
        if flag in args:
            i = args.index(flag)
            if i + 1 < len(args):
                overrides[flag[2:]] = args[i + 1]
    if cfg is None or reconfig:
        cfg = setup(cfg)
    if overrides:
        cfg.update(overrides)
        for k in ('watch', 'dest'):
            Path(cfg[k]).mkdir(parents=True, exist_ok=True)
        save_cfg(cfg)
    return cfg, once


def main():
    cfg, once = parse_flags(sys.argv[1:])
    watch, dest = Path(cfg['watch']), Path(cfg['dest'])
    print(f'监视: {watch}\n笔记: {dest}\n(改文件夹: --config 或编辑 config.json; Ctrl+C 停止)')
    pending, ignored, bad = {}, {}, set()
    if once:
        for p in sorted(watch.glob('*.zip')):
            try:
                process(p, cfg)
            except Exception as e:
                print(f'[错误] {p.name}: {e}')
        return
    try:
        while True:
            scan(watch, cfg, pending, ignored, bad)
            time.sleep(POLL)
    except KeyboardInterrupt:
        print('\n已停止。')


if __name__ == '__main__':
    main()