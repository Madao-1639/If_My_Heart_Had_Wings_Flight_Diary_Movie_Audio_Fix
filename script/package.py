# -*- coding: utf-8 -*-
"""把 `dist/` 打成发布用 ZIP，并做一次「解压即用」校验。

产物：`release/IMHFD_MovieAudioFix_v<版本>.zip`（版本号见下方 VERSION 常量）

ZIP 内结构（解压后全选拖入游戏根目录即可覆盖）：

    AdvHDLang.dll
    zh-CN/AdvHDLang.dll
    README.txt

用法:
    python script/package.py
"""
import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DIST = BASE / 'dist'
RELEASE = BASE / 'release'
#: 发布版本号。单处定义，无需单独维护 VERSION 文件。
VERSION = '1.0.0'


def collect(dist):
    """dist 下要打进包的文件（相对路径，正斜杠）。排除目录噪声。"""
    out = []
    for p in sorted(dist.rglob('*')):
        if p.is_dir():
            continue
        rel = p.relative_to(dist).as_posix()
        if rel.startswith('.') or '__pycache__' in rel:
            continue
        out.append(rel)
    return out


def main():
    if not DIST.exists():
        raise SystemExit('dist/ 不存在，先跑 script/build.py')

    # 先跑闸门，不通过不打包
    r = subprocess.run([sys.executable, '-X', 'utf8', str(BASE / 'script' / 'check.py')],
                       capture_output=True)
    if r.returncode != 0:
        print(r.stdout.decode('utf-8', 'replace'))
        raise SystemExit('闸门未通过，拒绝打包')

    files = collect(DIST)
    need = {'AdvHDLang.dll', 'zh-CN/AdvHDLang.dll', 'README.txt'}
    missing = need - set(files)
    if missing:
        raise SystemExit('dist/ 缺少必交付件: %s' % sorted(missing))

    version = VERSION
    RELEASE.mkdir(parents=True, exist_ok=True)
    out = RELEASE / ('IMHFD_MovieAudioFix_v%s.zip' % version)

    # 固定时间戳 → 可重现打包（同样输入出同样字节）
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel in files:
            info = zipfile.ZipInfo(rel, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, (DIST / rel).read_bytes())

    data = out.read_bytes()
    print('打包完成: %s' % out.name)
    print('  大小: %d 字节' % len(data))
    print('  sha256: %s' % hashlib.sha256(data).hexdigest())
    print()
    print('包内文件:')
    with zipfile.ZipFile(out) as z:
        for i in z.infolist():
            print('  %-24s %6d B' % (i.filename, i.file_size))

    # 解压即用校验：解到临时目录，逐文件与 dist 比对
    tmp = BASE / 'tmp' / 'verify_pack'
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    with zipfile.ZipFile(out) as z:
        z.extractall(tmp)

    ok = True
    for rel in files:
        a = (DIST / rel).read_bytes()
        b = (tmp / rel).read_bytes()
        if a != b:
            print('  [FAIL] 解压内容与 dist 不一致: %s' % rel)
            ok = False
    if ok:
        print()
        print('解压即用校验: 通过（%d 个文件逐字节一致）' % len(files))
    shutil.rmtree(tmp)

    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
