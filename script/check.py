# -*- coding: utf-8 -*-
"""发布件闸门。内容面校验，任何一项不过就拒绝交付。

校验对象：`dist/`（发布结构）或 `asset/`（如果只想验中间产物）。

六项检查：
  1. 部件齐全       —— 两份 DLL 都在
  2. 入口落位       —— AddressOfEntryPoint 落在 .stub 内
  3. 原有节零改动   —— 与原件比，.rdata / .rsrc 逐字节相同、VA 与大小不变
  4. 桩与定版件一致 —— .stub 内容必须等于 resource/advhdlang_stub.bin
  5. 桩内含扫描目标 —— .stub 里有 L"DirectSound:" 的逐字符比较指令
  6. 桩内含补丁 API —— .stub 里有 WriteProcessMemory 的逐字符比较指令

用法:
    python script/check.py            # 检查 dist/
    python script/check.py --dist     # 同上（build.py 调用）
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from tool import pehot  # noqa: E402

TARGET_DIR = BASE / 'dist'
ORIG_DIR = BASE / 'resource' / 'original'
STUB = BASE / 'resource' / 'advhdlang_stub.bin'

PAIRS = ['AdvHDLang.dll', 'zh-CN/AdvHDLang.dll']


def sections(data):
    p = pehot.PEInfo(data)
    return p, {s['name']: s for s in p.sections}


def match_name_in_stub(stub, name, wide):
    """在机器码里找编译器展开的逐字符比较序列。

    宽字符（如 L"DirectSound: "）→ cmpw $imm, disp(%edx)   = 66 83 7a dd ii / 66 83 3a ii
    窄字符（如 "WriteProcessMemory"）→ cmpb $imm, disp(%ebx) = 80 7b dd ii / 80 3b ii
    """
    seq = [ord(c) for c in name]
    m = 0
    i = 0
    while i + 2 < len(stub) and m < len(seq):
        step = 2 if wide else 1
        want = m * step
        if wide:
            if stub[i] == 0x66 and stub[i + 1] == 0x83:
                if stub[i + 2] == 0x3a and want == 0 and i + 3 < len(stub) \
                        and stub[i + 3] == seq[m]:
                    m += 1
                    i += 4
                    continue
                if stub[i + 2] == 0x7a and i + 4 < len(stub) \
                        and stub[i + 3] == want and stub[i + 4] == seq[m]:
                    m += 1
                    i += 5
                    continue
        else:
            if stub[i] == 0x80:
                if stub[i + 1] == 0x3b and want == 0 and i + 2 < len(stub) \
                        and stub[i + 2] == seq[m]:
                    m += 1
                    i += 3
                    continue
                if stub[i + 1] == 0x7b and i + 3 < len(stub) \
                        and stub[i + 2] == want and stub[i + 3] == seq[m]:
                    m += 1
                    i += 4
                    continue
        i += 1
    return m, len(seq)


def check_one(rel, pinned):
    problems = []
    dist_path = TARGET_DIR / rel
    orig_path = ORIG_DIR / rel

    if not dist_path.exists():
        return ['%s: 产物不存在' % rel]
    if not orig_path.exists():
        return ['%s: 原件不存在' % rel]

    after = dist_path.read_bytes()
    orig = orig_path.read_bytes()
    pa, sa = sections(after)
    po, so = sections(orig)

    # 1 + 2. 部件与入口
    if '.stub' not in sa:
        return ['%s: 缺少 .stub 节' % rel]
    stub_sec = sa['.stub']
    if not (stub_sec['vaddr'] <= pa.entry < stub_sec['vaddr'] + stub_sec['vsize']):
        problems.append('%s: 入口 0x%x 不在 .stub [0x%x, 0x%x) 内'
                        % (rel, pa.entry, stub_sec['vaddr'],
                           stub_sec['vaddr'] + stub_sec['vsize']))

    # 3. 原有节零改动
    for name in ('.rdata', '.rsrc'):
        if name not in sa or name not in so:
            problems.append('%s: 缺少 %s 节' % (rel, name))
            continue
        a, o = sa[name], so[name]
        if a['vaddr'] != o['vaddr']:
            problems.append('%s: %s VirtualAddress 变了 (0x%x -> 0x%x)'
                            % (rel, name, o['vaddr'], a['vaddr']))
        if a['vsize'] != o['vsize']:
            problems.append('%s: %s VirtualSize 变了 (0x%x -> 0x%x)'
                            % (rel, name, o['vsize'], a['vsize']))
        n = min(o['vsize'], a['vsize'])
        da = after[a['raddr']:a['raddr'] + n]
        do = orig[o['raddr']:o['raddr'] + n]
        if da != do:
            first = next(i for i in range(n) if da[i] != do[i])
            problems.append('%s: %s 内容被改（首个差异 @+0x%x）' % (rel, name, first))

    # 4. 桩与定版件一致
    stub_bytes = after[stub_sec['raddr']:stub_sec['raddr'] + stub_sec['vsize']]
    if pinned is None:
        problems.append('%s: 定版桩文件缺失' % rel)
    else:
        if len(stub_bytes) < len(pinned):
            problems.append('%s: .stub 比定版桩短（0x%x < 0x%x）'
                            % (rel, len(stub_bytes), len(pinned)))
        elif stub_bytes[:len(pinned)] != pinned:
            first = next((i for i in range(len(pinned))
                          if stub_bytes[i] != pinned[i]), None)
            problems.append('%s: .stub 与定版桩不一致（首个差异 @+0x%x）'
                            % (rel, first))

    # 5 + 6. 桩内含两个关键名字的比较指令
    got, total = match_name_in_stub(stub_bytes, 'DirectSound: ', wide=True)
    if got < total:
        problems.append('%s: .stub 里 "DirectSound:" 的比较指令不完整（%d/%d）'
                        % (rel, got, total))
    got, total = match_name_in_stub(stub_bytes, 'WriteProcessMemory', wide=False)
    if got < total:
        problems.append('%s: .stub 里 "WriteProcessMemory" 的比较指令不完整（%d/%d）'
                        % (rel, got, total))

    return problems


def main():
    if not TARGET_DIR.exists():
        print('目录不存在: %s（先跑 script/build.py）' % TARGET_DIR)
        return 1

    pinned = STUB.read_bytes() if STUB.exists() else None
    problems = []
    for rel in PAIRS:
        problems += check_one(rel, pinned)

    # 附带件
    readme = TARGET_DIR / 'README.txt'
    if not readme.exists():
        problems.append('README.txt 缺失（发布包必须带玩家说明）')
    elif readme.stat().st_size < 200:
        problems.append('README.txt 过短（%d B），疑似空壳' % readme.stat().st_size)

    if problems:
        print('闸门失败：')
        for p in problems:
            print('  -', p)
        return 1

    print('闸门通过（%d 份产物 + README.txt）' % len(PAIRS))
    for rel in PAIRS:
        d = (TARGET_DIR / rel).read_bytes()
        p, s = sections(d)
        print('  %-22s %5d B  entry=0x%x  .stub=0x%x'
              % (rel, len(d), p.entry, s['.stub']['vsize']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
