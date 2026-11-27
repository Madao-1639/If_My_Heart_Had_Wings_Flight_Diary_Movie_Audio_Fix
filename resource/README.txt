《在这苍穹展翅 - 飞行日志 -》影片无声修复  v1.0.0

修复游戏里所有影片（片头 OP、片尾 ED、PV 等）有画面但没有声音的问题。
本作为引擎自身缺陷：播放影片时会按启动页选定的音频设备把它指定给影片音轨，
这个指定虽成功，但该设备在 Windows 10 上收不到影片音频，整条音轨被直接丢掉。
本补丁让引擎不再指定任何音频设备，改由系统自行选择。

安装步骤
  1. 关闭游戏。
  2. 把本包里的 AdvHDLang.dll 与 zh-CN 文件夹复制进游戏目录，覆盖同名文件。
  3. 启动游戏，影片即有声音。

  游戏目录默认为 <Steam 库>/steamapps/common/IF MY HEART HAD WINGS FLIGHT DIARY/
  找不到时：Steam 库里右键游戏 → 管理 → 浏览本地文件。

其它说明
  - 想回到原版：Steam → 库中右键游戏 → 属性 → 已安装文件 → 验证游戏文件完整性。
    本补丁覆盖的两个 DLL 都在校验范围内，验证后会被换回官方版本。
  - 装完影片仍无声：① 确认两个 DLL 都覆盖成功（根目录一个、zh-CN 里一个）；
    ② 确认 Windows 当前的音频输出设备是你能听到声音的那个（设置 → 系统 → 声音）。
  - 个别杀毒软件可能对本补丁提示：它确实修改了 DLL 文件。不放心可不安装，
    代价是影片继续没有声音。

其他提示
  - 本补丁只适用 Steam 版游戏，不修改 AdvHD.exe，存档与成就等均不受影响。
  - 与本作的内容还原补丁完全独立、互不冲突，可同时使用，安装顺序不限。
  - 本补丁只修复影片音频，不修改游戏内容，也不包含任何游戏本体文件。

文件清单
  AdvHDLang.dll          根目录 · 替换件
  zh-CN\AdvHDLang.dll    简体中文语言包 · 替换件
  README.txt             本说明

================================================================

If My Heart Had Wings -Flight Diary- — Movie Audio Fix  v1.0.0

Fixes all movies (opening, ending, PV) playing with picture but no sound.
This is a flaw in the game engine itself: when a movie plays, the engine assigns
the audio device selected on the launcher screen to the movie's audio track. The
assignment succeeds, but that device cannot receive movie audio on Windows 10, so
the entire audio track is dropped. This patch stops the engine from naming any
audio device and lets the system pick one instead.

Installation
  1. Close the game.
  2. Copy AdvHDLang.dll and the zh-CN folder from this package into the game root,
     overwriting the existing files.
  3. Launch the game; movies will have sound.

  The game root is usually <Steam library>/steamapps/common/IF MY HEART HAD WINGS FLIGHT DIARY/
  If not found: right-click the game in Steam -> Manage -> Browse local files.

Notes
  - To revert: right-click the game in Steam -> Properties -> Installed Files ->
    Verify integrity of game files. Both DLLs this patch overwrites are within the
    verification scope and will be restored to the official versions.
  - Still silent after installing: (a) make sure both DLLs were copied (one in the
    game root, one inside zh-CN); (b) make sure the current audio output device in
    Windows is the one you can actually hear (Settings -> System -> Sound).
  - Some antivirus software may flag this patch: it does modify a DLL. If you would
    rather not install it, simply skip it — movies will stay silent as before.

Other notes
  - This patch is for the Steam release only. It does not modify AdvHD.exe, and it
    does not affect save files or achievements.
  - It is fully independent of this game's content restoration patch; both can be
    installed together in any order.
  - This patch only fixes movie audio. It does not change game content and contains
    no game files.

Files
  AdvHDLang.dll          game root · replacement
  zh-CN\AdvHDLang.dll    Simplified Chinese language pack · replacement
  README.txt             this file
