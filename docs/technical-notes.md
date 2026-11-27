# 影片音频修复原理与技术档案

> 面向维护者。玩家说明见 `resource/README.txt`，项目简介见 `README.md`。
> 本文只写**结论与机制**，不写排查过程；过程证据不入库。

---

## 1. 缺陷定位

### 现象

OP／ED／PV 等影片**画面正常、完全没有声音**；BGM／语音／音效正常。

### 引擎建图流程（`CMovieLayer`）

```
1. CoCreateInstance(CLSID_FilterGraph)
2. 枚举 CLSID_AudioRendererCategory，逐个比 FriendlyName：
     len(name) > 13  ∧  name[:13] == "DirectSound: "
     ∧  len(name[13:]) == len(AudioDevice)  ∧  name[13:] == AudioDevice
   （AudioDevice = HKCU\Software\MoeNovel\<游戏名>\AudioDevice）
3. 命中 → moniker->BindToObject(IID_IBaseFilter) → AddFilter(renderer, "AudioRenderer")
   不命中 → 完全不 AddFilter
4. AddSourceFilter(file, "SOURCE")
5. IBaseFilter::FindPin(L"Output")          ← 基本必失败（源滤镜引脚名随解码器不同）
6. 回退 → QueryInterface(IBasicAudio)
         + IGraphBuilder::RenderFile(file)
         + put_Volume(movieMute ? -10000 : dB(movieVolume))
```

**根因在第 3 步**：命中后 `AddFilter` 了一个**具名的** `DirectSound: <设备名>` 渲染器。
这种渲染器在 Windows 10／11 上音频引脚不收音频 ⇒ 第 6 步 `RenderFile` 返回
`VFW_S_AUDIO_NOT_RENDERED (0x00040258)` ⇒ **音频引脚被整个丢弃** ⇒ 无声。

第 5 步必失败本身不是问题（回退路径是对的）；问题是第 3 步已经占住了音频输出位置，
回退路径选不到别的设备。

### 触发条件

`AudioDevice` 有值**且**能在 waveOut 设备名表里匹配到。该值来自游戏设置里的
「音频输出设备」下拉框，只有在玩家动过那个设置后才写入注册表。

### 实测对照（32 位进程，与游戏同位数）

| `AudioDevice` | `RenderFile` 结果 | 声音 |
|---|---|---|
| 空 / 未设置 | `S_OK`（引擎不 `AddFilter`，由 `RenderFile` 自行选设备） | 有 |
| `耳机 (2- CX31993+97220 HiFi)` | `0x00040258` | **无** |

---

## 2. 为什么原版没有这个问题（版本溯源）

原版与 Steam 版是**两个版本的引擎**，不是同一份代码换皮：

| | 原版发行版 | Steam 版 |
|---|---|---|
| 文件版本 | **1.0.5.4** | **1.9.4.0** |
| 版权串 | `WillPlus Corp.` 2012-2013 | `MoeNovel` 2016-2018 |
| `.text` 熵 | 6.55（**未加壳**） | 8.0 量级（加壳） |

在 `AdvHD.exe` 里搜 GUID 字节序／UTF-16 字符串的实测结果：

| GUID ／字符串 | 原版 1.0.5.4 | Steam 1.9.4.0 | 含义 |
|---|---|---|---|
| `CLSID_FilterGraph` | 有 | 有 | 两版都用 DirectShow 播影片 |
| `IID_IMediaControl`／`IMediaSeeking`／`IVideoWindow` | 有 | 有 | 同上 |
| `IID_IBasicAudio` | 有 | 有 | 两版都能调音量 |
| **`CLSID_SystemDeviceEnum`** | **没有** | 有 | 设备枚举器入口 |
| **`CLSID_AudioRendererCategory`** | **没有** | 有 | 「音频渲染器」设备类 |
| **`AudioDevice`** | **没有** | 有 | 注册表键名 |

导入表：原版静态导入 `WINMM.dll` 与 `DSOUND.dll`；两版都静态导入 `ole32` 且都出现
`CoCreateInstance`（DirectShow 走 COM 动态加载，故都**不**静态导入 `quartz.dll`）。

**结论**：原版**从不枚举音频渲染设备**——建好 FilterGraph 后直接 `RenderFile`，由 DirectShow
自行选择设备。Steam 1.9.x 为做「输出设备可选」新增了「枚举 → 精确匹配 → `AddFilter`」，
`AudioDevice` 设置项与注册表键也是这时才有的。

> 不是「原版这套代码写得对」，而是**原版根本没有这套代码**。

### 同引擎线内对照（读目标 exe 内嵌 pdb 路径确定引擎版本）

| 样本 | 引擎版本 | 有「枚举+具名匹配」 | 有 `Default DirectSound Device` | 现象 |
|---|---|---|---|---|
| IMHHW 原版 | `1.02` | ❌ | ❌ | 不触发 |
| **IMHHW Steam** | **`1.72c`** | ✅ | ❌ | 有 `AudioDevice`，理论可触发 |
| **CROSS†CHANNEL Steam** | **`1.92a`** | ✅ | ❌ | 有 `AudioDevice`，理论可触发 |
| FD 原版 | `1.0.5.4` | ❌ | ❌ | 不触发 |
| **FD Steam** | **`1.94`** | ✅ | ❌ | **实测触发 ⇒ 静音** |
| ASFS 原版 | `1.41` | ✅ | ❌ | — |
| **ASFS Steam** | **`1.99a`** | ✅ | **✅** | 已修 |

> ⚠️ **必须区分原版与 Steam 版**：ASFS 原版 `1.41` / Steam `1.99a`、IMHHW 原版 `1.02` /
> Steam `1.72c`，同一作品两侧引擎版本完全不同。拿原版 exe 判 Steam 版行为会得出相反结论。
> 判据：读目标 exe 内嵌的 pdb 路径字面量（`VAdvHD-<版本>\...\AdvHD[_S].pdb`）。

`1.72c` 起就已存在该机制；`Default DirectSound Device` 保底直到 `1.99a` 才加入。

### 上游实际改了什么（Steam ASFS `1.99a` 实测）

上游新增了字面量 `Default DirectSound Device` —— 该字符串在 `1.99a` 出现 1 次，
在 `1.94` / `1.92a` / `1.72c` 里均出现 **0** 次。
即**具名匹配不成功时改用默认 DirectSound 渲染器**作为保底。

**本项目与上游的差异**：上游加保底分支；本项目让**所有候选都被跳过**，
交给 `RenderFile` 自行选设备。两者结果等价，但本项目只需 1 字节。

## 3. 修复思路

让**所有具名候选都被跳过** ⇒ 第 3 步一个渲染器都不加 ⇒ `RenderFile` 自行选择设备。

结果与上游 1.99a 的保底分支等价（都让 `RenderFile` 自行选设备），但只需改 **1 字节**。

**关于「设备选择」设置**：引擎不再按启动页所选设备绑定渲染器，
所以该设置不再影响影片音频（选项本身仍在、仍可改）。
「清空 `AudioDevice`」那种绕过达到的效果与此相同，但没有版本形态校验、也没有安全退化。

### 原版（1.0.5.4）的做法：mixer API，不指定渲染器

值得对照：原版**从不选择 DirectShow 音频渲染器**，音频渲染器完全交给 `RenderFile`；
它对「用户设置」的尊重体现在另一条路上 —— **Windows 混音器（mixer `WINMM` API）**。

原版导入表里有整套 `mixer*`（Steam 版没有）：

```
mixerOpen / mixerClose / mixerGetDevCapsW / mixerGetLineInfoW
mixerGetLineControlsW / mixerGetControlDetailsW / mixerSetControlDetails
```

建图代码（`0x4973a5` 起）只做三件事：

```asm
push $0x505970          ; CLSID_FilterGraph
call *0x5056b0          ; CoCreateInstance          ← 建图
push $0x516e8c          ; L"TextureRenderer"
...                     ; 挂视频渲染器（不涉及音频渲染器）
push $0x517084          ; IID_IBasicAudio
...                     ; QueryInterface + put_Volume
```

混音器打开时设备 ID 取自全局 `0x532d10`（`0x490a70` 处）：

```asm
mov  eax, [0x532d10]    ; uDeviceID
push $0x10000
push 0
push eax
push 0
push esi
call *0x505540          ; mixerOpen
```

| 全局 `0x532d10` | 写入点 | 含义 |
|---|---|---|
| 初值 | `0x411821`：`mov dword ptr [0x532d10], 0` | `0` = `MIXER_USE_WAVE_MAPPER`（映射到默认波形输出） |
| 运行期 | `0x41119f`：`mov [0x532d10], ebp` | 由函数 `0x40feb0` 的参数赋值（来自设置界面） |

> **两点必须分清**：旧版「用户设置生效」生效的是**音量控制的作用对象**
> （`mixerSetControlDetails` 作用于用户所选设备的音量线），
> **不是**「把音频流送到用户所选设备」。音频流向始终由 `RenderFile` 决定。

### 可行方向（当前未采用）

若要真正让启动页的「音频输出设备」生效（即音频流真的送到用户所选设备），
候选方向如下。当前交付采用「跳过全部候选」的 1 字节方案，以下均未实施。

| 方案 | 做法 | 能否真正尊重用户选择 | 备注 |
|---|---|---|---|
| A | 复刻上游 1.99a 保底：具名匹配失败时改用 `Default DirectSound Device` | ❌ | 用户选了不可用设备时仍退回别的；且需腾代码空间新增字符串与分支 |
| B | 具名匹配失败时，改试**同一设备的其他渲染器实现**（如无 `DirectSound: ` 前缀的 WASAPI/MMDevice 版） | ⚠️ 取决于本机是否存在这类变体 | 需先只读枚举 `CLSID_AudioRendererCategory` 的全部 FriendlyName 确认命名形态；改动量可能较小 |
| C | 自建 filter graph + WASAPI `IAudioClient` 精确绑定设备 | ✅ | 等于重写 `CMovieLayer`，与窗口/播放控制/事件耦合深，工作量与风险最高 |
| D | 保留当前补丁（不绑渲染器），另用 mixer 按用户所选设备**控制音量** | ⚠️ 仅音量 | 即原版思路。音频流向仍由 `RenderFile` 决定，不能改变输出设备 |

方案 B 的前置调研是纯只读的：枚举本机该 category 下所有 filter 的 FriendlyName，
看同一物理设备是否存在非 `DirectSound: ` 前缀的渲染器。

### 目标字节

```
0x75 (jne +rel8)  →  0xEB (jmp +rel8)
```

原义「不匹配才跳过本候选」变成「无条件跳过」。所有候选跳过，`AddFilter` 不执行。

---

## 4. 定位方式（不写死 RVA）

FD 的 exe 加壳、各版本布局不同，必须**运行时扫描**：

1. 宿主基址 = **`PEB + 0x08`**（`ImageBaseAddress`；文档常写 `+0x10`，**不要照抄**）
2. kernel32 = `PEB->Ldr(+0x0C)->InInitOrder(+0x1C)` **走 2 步，取 `cur[2]`**
   （`InInitOrder` 的 `LIST_ENTRY` 在 entry `+0x10` ⇒ 走链后 `cur` 已含该偏移，
   `cur[2]` 即 entry `+0x18` 的 `DllBase`）
3. `.rdata` 按 2 字节步长找 `L"DirectSound: "`（13 wchar + NUL）⇒ 绝对 VA
4. `.text` **逐字节**找该 VA 的 4 字节小端出现 ⇒ `mov edx, imm32` 的**立即数起点**（记 `ref`）
5. 以 `ref` 为基准做形态校验（`b[-1]` 必须是 `0xBA`）：

| 形态 | 引擎 | 判据 | `jne` 位置 |
|---|---|---|---|
| ① 内联比较循环 | 1.72c（IMHHW Steam） | `b[4..8)=0F 43 4D D8`、`b[8..11)=66 8B 01`、`b[11..14)=66 3B 02` | `ref+14` |
| ② memcmp | **1.94（FD Steam，本项目）** | `b[4]=E8`、`b[9..12)=83 C4 04`、`b[12..14)=85 C0` | `ref+14` |

两种形态的 `jne` **都在 `ref+14`**，值必须是 `0x75`；任何一项不符 ⇒ **什么都不改**（安全退化）。

6. `WriteProcessMemory(GetCurrentProcess(), ref+14, &{0xEB}, 1, &n)`，`n == 1` 才算成功

### 实测值（FD 1.94 中文语言包）

- `ref` RVA = `0xc08fb`，VA = `0x004c08fb`，补丁点 VA = `0x004c0909`
- 形态 = ②
- 扫描逻辑在脱壳件上的端到端验证：IMHHW 1.72c 得 `0x4b5c49`（形态①，`0x5a→0xeb` 成功）；
  ASFS 1.99a 形态不符（已是 `0x0F 93 85` 的上游改法）⇒ **正确退化**

---

## 5. 实现机制

### 载体：`AdvHDLang.dll`

- 引擎**自己会 `LoadLibrary`** 它（语言包）
- 纯资源 DLL：`AddressOfEntryPoint = 0`，没有 `DllMain` ⇒ 加一个不覆盖任何既有行为
- 无 `.reloc` 节 ⇒ 代码必须零重定位
- **不改 `AdvHD.exe`**、不碰系统 DLL

### PE 手术（`tool/pehot.py`）

```
1. 计算 headers 增长量，把原各节的文件数据整体后移（节的 VA 全不变 ⇒ 资源树免修）
2. 节表末尾写新节 .stub（VA=0x4000，Flags=0xE0000020：代码+可执行+可读+可写）
3. 拷入定版桩
4. 改 AddressOfEntryPoint / SizeOfImage / SizeOfHeaders / NumberOfSections
```

原有节**逐字节不变**：

| 文件 | 原件 | 产物 |
|---|---|---|
| `AdvHDLang.dll` | 6144 B | **8192 B** |
| `zh-CN/AdvHDLang.dll` | 5632 B | **7680 B** |

两份是**不同的原件**（`zh-CN/` 那份小 512 B），必须分别手术。

### 桩的执行（`DllMain` 里）

```
reason != 1              → 直接返回（只在 DLL_PROCESS_ATTACH 做事）
PEB → 宿主基址 → kernel32
导出表找 WriteProcessMemory
段表 → 找 .rdata / .text 范围
扫描 + 形态校验（任一不符 → return，安全退化）
WriteProcessMemory(GetCurrentProcess(), ref+14, &{0xEB}, 1, &n)   → n==1 才算成功
```

---

## 6. 实现约束（改桩之前必须知道）

| 约束 | 原因 |
|---|---|
| **`DllMain` 里禁止用 `VirtualProtect` 改宿主页** | 实测必崩 ⇒ 加载器回滚 ⇒ DLL 从模块表消失（整个进程无该模块）。改用 `WriteProcessMemory`，它内部处理页保护 |
| `CreateFileA` / `CreateThread` 不可用 | loader lock |
| 追加节是 `PAGE_EXECUTE_WRITECOPY` | 直接写触发 COW 失败 ⇒ `ERROR_DLL_INIT_FAILED` |
| 代码必须**零重定位** | 原件无 `.reloc` 节，绝对地址不会被修正 |
| 导出名比较必须**逐字符 + NUL** | 名称长度非 4 倍数时（如 `WriteProcessMemory` = 18）按 4 字节分组会读到串尾之后 ⇒ 永不匹配 |
| `AddressOfNameOrdinals` 是 **u16** 数组 | 按 u32 读得垃圾值 ⇒ 索引越界崩 |
| 索引前必须 `idx < NumberOfFunctions` | 否则越界读页外 ⇒ AV |
| **调试必须打到「游戏主体」进程** | 见下节 |

### 零重定位编译参数

```
-O2 -fno-reorder-blocks-and-partition -fno-tree-vectorize -fno-pic \
-fno-stack-protector -fno-asynchronous-unwind-tables
```

- 缺 `-fno-tree-vectorize` → 生成 SSE 常量池 → 引入重定位
- 缺 `-fno-reorder-blocks-and-partition` → 生成 `.text.unlikely` → 引入重定位
- **字符串字面量也会引入 `.rdata` 引用** ⇒ 导出名比较只能写逐字符立即数，
  不能用 `const char[]` 常量

重新编译后提取桩：

```
i686-w64-mingw32-gcc <上述参数> -c -o stub.o tool/src/advhdlang_movie_audio.c
objdump -r stub.o | grep -c 'DISP32\|dir32'     # 必须为 0
# 取 .text 节内容写入 resource/advhdlang_stub.bin
```

---

## 7. 进程结构（排查时最容易踩的坑）

游戏有**两级 `AdvHD.exe` 进程**：

| | 启动页（设置对话框） | 游戏主体 |
|---|---|---|
| 窗口类 | `#32770`（标准对话框） | 游戏渲染窗口 |
| 内存 | ~52 MB | ~150 MB |
| **模块数** | **1** | **~96** |
| **加载 `AdvHDLang.dll`** | ❌ **不加载** | ✅ 加载 |

**启动页不会自动进入游戏主体**，必须点它的 OK 按钮。

> 对着启动页测「DLL 有没有加载／补丁有没有生效」**必然得到错误的否定结论**。
> 判据：模块数 > 50 或内存 > 100 MB 的才是游戏主体。

---

## 8. 构建与发布

```
resource/original/{,zh-CN/}AdvHDLang.dll   原件（构建输入，只读）
resource/advhdlang_stub.bin                定版桩（1088 B 零重定位机器码）
resource/README.txt                        玩家说明（随包分发）

script/build.py     原件 + 桩 → dist/{AdvHDLang.dll, zh-CN/AdvHDLang.dll, README.txt}
                    构建后自动跑闸门，不通过拒绝产出
script/check.py     六项内容面校验（见下）
script/package.py   跑闸门 → 打 ZIP → 解压回读逐字节比对
```

### 闸门六项（`script/check.py`）

1. 部件齐全 —— 两份 DLL 都在
2. 入口落位 —— `AddressOfEntryPoint` 落在 `.stub` 内
3. 原有节零改动 —— `.rdata`／`.rsrc` 逐字节相同，VA 与大小不变
4. 桩与定版件一致 —— `.stub` 内容必须等于 `resource/advhdlang_stub.bin`
5. 桩内含扫描目标 —— 有 `L"DirectSound:"` 的逐字符比较指令
6. 桩内含补丁 API —— 有 `WriteProcessMemory` 的逐字符比较指令

第 5／6 项按**编译器实际展开的指令模式**校验：

- 宽字符 → `cmpw $imm, disp(%edx)` = `66 83 7a dd ii`（disp=0 时为 `66 83 3a ii`）
- 窄字符 → `cmpb $imm, disp(%ebx)` = `80 7b dd ii`（disp=0 时为 `80 3b ii`）

### 负向用例（已验证会被拦住）

| 注入的坏产物 | 触发项 |
|---|---|
| 空桩（只留 `xor eax,eax; ret`） | 4 |
| 改坏 `.rsrc` 内容 | 3 |
| 改坏 `DirectSound` 扫描目标字符 | 4 + 5 |
| 改坏 `WriteProcessMemory` 名字字符 | 4 + 6 |
| 入口点改到 `.stub` 之外 | 2 |

---

## 9. 发布形态

ZIP 内结构与游戏目录一致，**解压后全选拖入游戏根目录覆盖即可**：

```
AdvHDLang.dll
zh-CN/AdvHDLang.dll
README.txt
```

选择「覆盖而非新增」是刻意的：`AdvHDLang.dll` 必须**替换**游戏里同名文件才生效，
不能改名并行存在（引擎只按固定名加载）。

### 还原途径

| 渠道 | 方法 |
|---|---|
| Steam | 属性 → 已安装文件 → 验证游戏文件完整性（会换回官方件） |
| 其他渠道 | **必须自行备份**原件再覆盖（`README.txt` 已强调） |

`AdvHDLang.dll` **在 Steam 的校验名单内**（实测：验证完整性会换回官方件），
所以 Steam 用户有官方还原途径。但发布形态是纯文件覆盖、不留安装器，
项目自身不提供回滚——**非 Steam 渠道的用户没有等价手段**，
必须在 `README.txt` 里显式要求自行备份。这是「结构简单、拖拽即用」的代价。

---

## 10. 与内容还原补丁的关系

**完全独立、互不冲突**：

- 本补丁只改 `AdvHDLang.dll` 的一份副本的**入口点**（新增代码节），
  资源树（`LoadStringW` 的全部字符串）**逐字节不变**
- 内容还原补丁改的是 `*.arc`／裸 `RIO/*.ws2`，不碰 `AdvHDLang.dll`
- 两者可同时安装，**顺序不限**

> 技术细节：内容还原补丁若将来也要动 `AdvHDLang.dll`（例如翻译其资源字符串），
> 两者会冲突——届时需合并为同一个手术产物。

---

## 11. 诊断工具

`tool/movie_audio.py` —— 只读，不修改任何东西：

```
python tool/movie_audio.py
```

报告：读到的 `AudioDevice`、它在 waveOut 设备名表里的匹配情况、
按引擎匹配逻辑会命中哪个渲染器、以及由此产生的静音推论。

用途：玩家报告「影片没声音」时，先跑这个确认是否命中本缺陷，
再决定装不装补丁。
