# -*- coding: utf-8 -*-
"""构建发布件：从原件 + 定版桩生成两份 AdvHDLang.dll，并组装成「仿游戏目录」结构。

产物布局（直接全选拖入游戏根目录即可覆盖）：

    dist/
      AdvHDLang.dll          根目录（通用/英文）
      zh-CN/
        AdvHDLang.dll        简体中文语言包
      README.txt             给玩家的说明

设计要点：
  * 只读 `resource/original/` 的原件与 `resource/advhdlang_stub.bin` 的定版桩，
    不依赖任何外部目录，项目自包含。
  * 幂等：产物已存在且字节一致则跳过。
  * 构建后自动跑一次闸门（`script/check.py`），不通过则拒绝产出 dist。
"""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from tool import pehot  # noqa: E402

ORIG_DIR = BASE / 'resource' / 'original'
STUB = BASE / 'resource' / 'advhdlang_stub.bin'
DIST = BASE / 'dist'

#: 交付路径 → 原件路径（相对 resource/original/）
TARGETS = {
    'AdvHDLang.dll': 'AdvHDLang.dll',
    'zh-CN/AdvHDLang.dll': 'zh-CN/AdvHDLang.dll',
}

README_TXT = BASE / 'resource' / 'README.txt'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def build_one(rel, origin_rel, stub):
    origin_path = ORIG_DIR / origin_rel
    if not origin_path.exists():
        raise SystemExit('缺少原件: %s' % origin_path)
    orig = origin_path.read_bytes()
    after, info = pehot.add_stub(orig, stub, entry_offset=0, extra_write=True)
    problem = pehot.verify(orig, after, len(stub))
    if problem:
        raise SystemExit('%s 手术验收失败: %s' % (rel, problem))
    return orig, after, info


def main():
    if not STUB.exists():
        raise SystemExit('缺少定版桩: %s' % STUB)
    stub = STUB.read_bytes()
    print('定版桩: %d 字节' % len(stub))
    print()

    DIST.mkdir(parents=True, exist_ok=True)

    built = {}
    for rel, origin_rel in TARGETS.items():
        orig, after, info = build_one(rel, origin_rel, stub)
        out = DIST / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        state = 'skip'
        if not out.exists() or out.read_bytes() != after:
            out.write_bytes(after)
            state = 'write'
        built[rel] = after
        print('  %-22s %5d -> %5d B  entry=0x%-4x  %s'
              % (rel, len(orig), len(after), info['entry'], state))

    # README.txt 随包分发
    if not README_TXT.exists():
        raise SystemExit('缺少 %s' % README_TXT)
    dst_readme = DIST / 'README.txt'
    if not dst_readme.exists() or dst_readme.read_bytes() != README_TXT.read_bytes():
        shutil.copyfile(README_TXT, dst_readme)
        print('  %-22s %s' % ('README.txt', 'write'))
    else:
        print('  %-22s %s' % ('README.txt', 'skip'))

    print()
    print('产物 sha256:')
    for rel, data in built.items():
        print('  %-22s %s' % (rel, sha256(data)[:32]))

    print()
    print('跑闸门 ...')
    r = subprocess.run([sys.executable, '-X', 'utf8',
                        str(BASE / 'script' / 'check.py'), '--dist'],
                       capture_output=True)
    out = r.stdout.decode('utf-8', 'replace')
    print(out.rstrip())
    if r.returncode != 0:
        err = r.stderr.decode('utf-8', 'replace')
        if err.strip():
            print(err.rstrip())
        raise SystemExit('闸门未通过，拒绝交付')
    return 0


if __name__ == '__main__':
    sys.exit(main())
