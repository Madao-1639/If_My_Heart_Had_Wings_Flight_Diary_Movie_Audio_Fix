简体中文 | [English](README_en.md)

# 在这苍穹展翅 - 飞行日志 - 影片无声修复

修复 Steam 版[《If My Heart Had Wings -Flight Diary-》](https://store.steampowered.com/app/923810/)里
**影片只有画面、没有声音**的问题（片头、片尾、PV 等全部影片）。

> 本补丁只处理影片声音，不修改游戏内容，也不包含任何游戏本体文件。仅供已购买正版游戏的用户使用。

![Beamer](https://shared.steamstatic.com/store_item_assets/steam/apps/923810/library_hero.jpg?t=1573643900)

---

## 问题表现

这是**游戏引擎（AdvHD 1.94）自身的问题**，与你的电脑、声卡、系统设置都无关。

播放影片时，引擎会按启动页里选定的那个音频设备，把它指派给影片的音轨。
这个指派虽然成功了，但被指派的设备在 Windows 10 上无法接收影片音频，
于是整条音轨被直接丢掉，表现为画面照常播放却没有声音。

## 安装

从 [Releases](../../releases) 下载 `IMHFD_MovieAudioFix_vX.X.X.zip`，解压后：

1. 你会看到 `AdvHDLang.dll`、`zh-CN` 文件夹
2. 把这些**全部选中**，拖进游戏根目录，提示覆盖时选**覆盖**

游戏根目录一般位于 `<Steam 库>\steamapps\common\IF MY HEART HAD WINGS FLIGHT DIARY`。
Steam 库里右键游戏 → 管理 → 浏览本地文件 可直接打开。

安装完成即可启动游戏，影片就有声音了。

如果影片仍然没声，先确认 Windows 当前的音频输出设备是你能听到声音的那个
（设置 → 系统 → 声音）。

## 卸载与恢复

本补丁覆盖的两个 DLL 都在 Steam 的校验范围内，因此还原只需要：

1. Steam 库中右键游戏 → 属性
2. 已安装文件 → 验证游戏文件完整性


## 会被修改的文件

| 文件 | 说明 |
|---|---|
| `AdvHDLang.dll` | 游戏的语言资源文件（英文／通用） |
| `zh-CN/AdvHDLang.dll` | 游戏的语言资源文件（简体中文） |

除这两个文件外**不改动任何东西**：不碰 `AdvHD.exe`、不碰游戏数据归档、不写注册表、不动存档。

## 与其他补丁共存

与本作的[内容还原补丁](https://github.com/Madao-1639/If_My_Heart_Had_Wings_Flight_Diary_Content_Restoration_Patch)**完全独立、互不冲突**，可同时安装，**顺序不限**。

---

## 修复方式

让引擎**不再指定任何音频设备**——匹配循环里那处「不匹配就跳过本候选」的条件判断改成无条件跳过，
于是所有候选都不被选中，引擎一个渲染器都不绑定，影片音频交由 DirectShow 自行选择播放设备。

写法上不改宿主 exe：引擎会自己加载 `AdvHDLang.dll`（语言资源 DLL），
在它的加载入口里完成上面这一步内存改写。

改写前**逐字节校验目标形态**，任何一项不符就什么都不做；
上游已修复的 1.99a 及更晚版本形态不同，会自动不生效，不会二次破坏。

因此引擎**不再把影片音频绑到某个具名设备**，交由 DirectShow 自行选择；
启动页里的「音频输出设备」选择与影片音频无关了。

## 引擎版本背景

这套「枚举音频渲染器 → 按设备名精确匹配 → 绑定」的机制，在 AdvHD 引擎 **1.72c 起**就已存在。
本项目所在的作品用的是 **1.94**，其中没有任何保底处理：一旦匹配成功且绑定的设备在
Windows 10 上不可用，音轨就被整体丢弃。直至 **1.99a** 才加入保底机制： `Default DirectSound Device`，具名匹配不成功时
改用默认渲染器。

实测样本（引擎版本读各自 exe 内嵌的 pdb 路径字面量）：

| 样本 | 引擎版本 | 有枚举机制 | 有 `Default DirectSound Device` |
|---|---|---|---|
| IMHHW Steam | `1.72c` | ✅ | ❌ |
| CROSS†CHANNEL Steam | `1.92a` | ✅ | ❌ |
| **IMHHW FD Steam（本作）** | **`1.94`** | ✅ | ❌ |
| ASFS Steam | `1.99a` | ✅ | ✅ |

形态判据在 1.72c（内联比较循环）与 1.94（`memcmp`）之间也不同，
本项目对两种形态都做了校验，详见 [docs/technical-notes.md](docs/technical-notes.md)。

## 构建

依赖 Python 3.10+；重新编译桩另需 MinGW-w64（i686）。

```bash
python script/build.py      # 原件 + 定版桩 → dist/，构建后自动跑闸门
python script/package.py    # 跑闸门 → 打 ZIP → 解压回读逐字节比对
```

## 工程结构

```
resource/original/{,zh-CN/}AdvHDLang.dll   原件（构建输入，只读）
resource/advhdlang_stub.bin                定版桩（零重定位机器码）
resource/README.txt                        随包分发的用户说明
tool/pehot.py                              PE 手术：追加代码节 + 设入口点
tool/src/advhdlang_movie_audio.c           桩源码（注释含全部实现约束）
tool/movie_audio.py                        只读诊断（渲染器匹配与静音推论）
script/{build,check,package}.py            构建 / 闸门 / 打包
```

闸门 `script/check.py` 做六项内容面校验，已用五类负向用例验证会被拦住。
