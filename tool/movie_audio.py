"""影片（OP/ED/PV 等）音频诊断：报告引擎会命中哪个 DirectShow 渲染器，并给出静音推论。

本作引擎（AdvHD 1.94）的影片链路是进程内 DirectShow（`CMovieLayer`）：
  1. `CoCreateInstance(CLSID_FilterGraph)`
  2. 在 `CLSID_AudioRendererCategory` 里按 **FriendlyName 精确匹配** 挑渲染器：
     `len(name) > 13` ∧ `name[:13] == "DirectSound: "`
     ∧ `len(name[13:]) == len(AudioDevice)` ∧ `name[13:] == AudioDevice`
     （`AudioDevice` = 启动页「音频输出设备」下拉框的选择，
       存于 `HKCU\\Software\\MoeNovel\\<游戏名>\\AudioDevice`）
  3. 命中 → `AddFilter(renderer, "AudioRenderer")`；不命中 → 完全不 AddFilter
  4. `AddSourceFilter(file, "SOURCE")`
  5. `FindPin("Output")` —— 现代 quartz/ASF Reader 的引脚名不同，此调用返回
     `VFW_E_NOT_FOUND (0x80040216)`
  6. 失败 ⇒ 回退 `RenderFile` + `put_Volume(movieMute ? -10000 : dB(movieVolume))`

**缺陷**：第 2 步一旦命中，图里就有一个绑定了具体设备的 `DirectSound:` 渲染器，
`RenderFile` 随即返回 `VFW_S_AUDIO_NOT_RENDERED (0x00040258)`，音频引脚被整个丢弃
⇒ **画面正常、全程静音**，且与选哪个设备无关。

这是引擎侧缺陷（详见 `docs/technical-notes.md`「缺陷定位」），与本补丁无关。

用法：
    python tool/movie_audio.py            # 报告命中情况与推论
    python tool/movie_audio.py --json     # 机器可读

判据来源：`docs/technical-notes.md`「缺陷定位」与「版本溯源」。
"""
import argparse
import ctypes
import json
import math
import os
import sys
import winreg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

REG_PATH = r'Software\MoeNovel\IF MY HEART HAD WINGS -Flight Diary-'
DIRECTSOUND_PREFIX = u'DirectSound: '

VFW_S_AUDIO_NOT_RENDERED = 0x00040258
VFW_E_UNSUPPORTED_AUDIO = 0x8004025C
VFW_E_NO_AUDIO_HARDWARE = 0x80040256
VFW_E_NOT_FOUND = 0x80040216

HRESULT_NAMES = {
    VFW_S_AUDIO_NOT_RENDERED: 'VFW_S_AUDIO_NOT_RENDERED（音频引脚被丢弃 ⇒ 静音）',
    VFW_E_UNSUPPORTED_AUDIO: 'VFW_E_UNSUPPORTED_AUDIO（渲染器不接受该音频格式）',
    VFW_E_NO_AUDIO_HARDWARE: 'VFW_E_NO_AUDIO_HARDWARE（渲染器没有可用输入）',
    VFW_E_NOT_FOUND: 'VFW_E_NOT_FOUND（FindPin("Output") 失败）',
}

# 真正带音轨的影片（其余 E FMOVIE_* 是剧情内短特效片，两版皆静音轨）
MOVIES_WITH_AUDIO = ('FDOP_', 'FDED_', 'PV_', 'EFMOVIE_FD04_')


def hresult_text(code):
    return HRESULT_NAMES.get(code, '0x%08x' % code)


def read_audio_settings():
    """读游戏写入的音频设置。值缺失时返回 None，不抛异常。"""
    out = {}
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH)
    except OSError:
        return out
    for name in ('AudioDevice', 'movieVolume', 'movieMute',
                 'bgmVolume', 'bgmMute', 'charVolume'):
        try:
            out[name] = winreg.QueryValueEx(key, name)[0]
        except OSError:
            out[name] = None
    return out


def waveout_names():
    """引擎设置界面里的设备名就是 waveOut 名（`AudioDevice` 的取值域）。"""
    winmm = ctypes.WinDLL('winmm')

    class WAVEOUTCAPSW(ctypes.Structure):
        _fields_ = [('wMid', ctypes.c_ushort), ('wPid', ctypes.c_ushort),
                    ('vDriverVersion', ctypes.c_uint),
                    ('szPname', ctypes.c_wchar * 256),
                    ('dwFormats', ctypes.c_uint), ('wChannels', ctypes.c_ushort),
                    ('wReserved1', ctypes.c_ushort), ('dwSupport', ctypes.c_uint)]

    names = []
    for i in range(winmm.waveOutGetNumDevs()):
        caps = WAVEOUTCAPSW()
        if winmm.waveOutGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
            names.append(caps.szPname)
    return names


def engine_rule_matches(renderer_name, device):
    """引擎 0x4b5c51 的判据，逐字复刻。"""
    if len(renderer_name) <= len(DIRECTSOUND_PREFIX):
        return False
    if not renderer_name.startswith(DIRECTSOUND_PREFIX):
        return False
    rest = renderer_name[len(DIRECTSOUND_PREFIX):]
    return len(rest) == len(device) and rest == device


def db_from_milli(value):
    """引擎 0x4d2a10：0..1000 刻度 -> 0..-10000 (dB*100)；0 直接给 -10000。"""
    if value is None:
        return None
    value = max(0, min(1000, int(value)))
    if value == 0:
        return -10000
    return int(round(20.0 * math.log10(value / 1000.0) * 100.0))


def movie_files():
    """游戏目录下的影片文件（引擎用 `.dat` 名字直接播，不是归档成员）。"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cands = []
    env = os.environ.get('IMHFD_GAME_DIR')
    if env:
        cands.append(env)
    try:
        import paths
        cands.append(os.path.dirname(paths.STEAM))
    except Exception:
        pass
    for base in cands:
        if not base or not os.path.isdir(base):
            continue
        dats = sorted(f for f in os.listdir(base) if f.lower().endswith('.dat'))
        if dats:
            return base, dats
    return None, []


def analyse():
    """纯计算，返回 dict（report / report_json 共用）。"""
    settings = read_audio_settings()
    device = settings.get('AudioDevice')
    names = waveout_names()
    hit = device is not None and engine_rule_matches(DIRECTSOUND_PREFIX + device, device)
    vol = settings.get('movieVolume')
    mute = settings.get('movieMute')
    base, dats = movie_files()
    with_audio = [d for d in dats if d.upper().startswith(MOVIES_WITH_AUDIO)]
    silent_by_design = [d for d in dats if d not in with_audio]
    return {
        'registry_path': REG_PATH,
        'audio_device': device,
        'waveout_names': names,
        'engine_target_name': (DIRECTSOUND_PREFIX + device) if device is not None else None,
        'engine_rule_would_match': hit,
        'device_in_waveout_table': device in names if device is not None else False,
        'movie_volume': vol,
        'movie_mute': mute,
        'fallback_put_volume': (-10000 if mute else db_from_milli(vol)),
        'game_dir': base,
        'movies_with_audio': with_audio,
        'movies_silent_by_design': silent_by_design,
    }


def report():
    a = analyse()
    print('=== 影片音频诊断（引擎 DirectShow 选择器）\n')
    if a['audio_device'] is None:
        print('读不到 %s 的 AudioDevice（该用户下还没写过设置）。' % a['registry_path'])
        print('⇒ 引擎用空串匹配，必然不命中 ⇒ 不绑定任何渲染器，有声但设备选择失效。')
    else:
        print('注册表 AudioDevice = %r（长度 %d）'
              % (a['audio_device'], len(a['audio_device'])))

    print('\nwaveOut 设备名（引擎设置界面可选值的来源）：')
    for n in a['waveout_names']:
        print('   %r（长度 %d）' % (n, len(n)))

    if a['engine_target_name'] is not None:
        print('\n引擎要匹配的渲染器名 = %r' % a['engine_target_name'])
        if a['engine_rule_would_match']:
            print('  ⇒ 匹配成立：引擎会 AddFilter 这个「指定设备的 DirectSound 渲染器」')
        else:
            print('  ⇒ 匹配不成立：引擎不加任何音频渲染器')

    print('\nmovieVolume = %r  movieMute = %r'
          % (a['movie_volume'], a['movie_mute']))
    if a['fallback_put_volume'] is not None:
        print('  回退分支会 put_Volume(%d)'
              % a['fallback_put_volume'])

    print('\n游戏目录影片：%s' % (a['game_dir'] or '未找到（设 IMHFD_GAME_DIR 指向游戏根目录）'))
    if a['movies_with_audio']:
        print('  真正带音轨（受本缺陷影响）：%d 个' % len(a['movies_with_audio']))
        for n in a['movies_with_audio']:
            print('     %s' % n)
    if a['movies_silent_by_design']:
        print('  剧情内短特效片（两版都是静音轨，不受影响）：%d 个' % len(a['movies_silent_by_design']))

    print('\n--- 结论 ---')
    if a['engine_rule_would_match']:
        print('AudioDevice 取自 waveOut 名表 ⇒ 引擎必然匹配到 `DirectSound: <设备>`')
        print('⇒ 图里存在具名 DirectSound 渲染器 ⇒ RenderFile 返回')
        print('   %s' % hresult_text(VFW_S_AUDIO_NOT_RENDERED))
        print('⇒ 音频引脚被整个丢弃 ⇒ 影片静音。')
        print()
        print('这与选哪个设备无关。装上本补丁后可修复（见 README.md）。')
    else:
        print('AudioDevice 不在 waveOut 名表内 ⇒ 引擎匹配不命中 ⇒ 不 AddFilter')
        print('⇒ 由 RenderFile 自行选设备 ⇒ 影片有声（但启动页的设备选择不生效）。')
    print()
    print('上游 1.99a 已修：在候选匹配成功后多加一道可用性判定，')
    print('不可用就当作该候选无效，最终退回 RenderFile 自行选设备。本作 1.94 早于该修复。')
    return 0


def report_json():
    print(json.dumps(analyse(), ensure_ascii=False, indent=1))
    return 0


def main():
    ap = argparse.ArgumentParser(description='影片音频（DirectShow 选择器）诊断')
    ap.add_argument('--json', action='store_true', help='机器可读输出')
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    return report_json() if args.json else report()


if __name__ == '__main__':
    sys.exit(main())
