[简体中文](README.md) | English

# If My Heart Had Wings -Flight Diary- — Movie Audio Fix

Fixes **movies that play with picture but no sound** in the Steam release of
[If My Heart Had Wings -Flight Diary-](https://store.steampowered.com/app/923810/)
— opening, ending, PV, all of them.

> This patch only deals with movie audio. It does not change game content and
> contains no game files. For owners of a legitimately purchased copy only.

![Beamer](https://shared.steamstatic.com/store_item_assets/steam/apps/923810/library_hero.jpg?t=1573643900)

---

## What it looks like

This is a **flaw in the game engine itself (AdvHD 1.94)** — nothing to do with your
PC, sound card, or system settings.

When a movie plays, the engine takes the audio device selected on the launcher screen
and assigns it to the movie's audio track. The assignment succeeds, but that device
cannot receive movie audio on Windows 10, so the entire audio track is dropped —
the picture plays, no sound comes out.

## Installation

Download `IMHFD_MovieAudioFix_vX.X.X.zip` from [Releases](../../releases), then:

1. You get `AdvHDLang.dll` and a `zh-CN` folder
2. Select **both**, drag into the game root, and choose **overwrite** when prompted

The game root is typically
`<Steam library>\steamapps\common\IF MY HEART HAD WINGS FLIGHT DIARY`.
Right-click the game in Steam → Manage → Browse local files.

Launch the game afterwards and the movies will have sound.

If movies are still silent, first check that the current audio output device in
Windows is the one you can actually hear (Settings → System → Sound).

## Uninstalling

Both DLLs this patch overwrites are within Steam's verification scope, so restoring
them only takes:

1. Right-click the game in Steam → Properties
2. Installed Files → Verify integrity of game files

## Files modified

| File | Notes |
|---|---|
| `AdvHDLang.dll` | the game's language resource file (English / generic) |
| `zh-CN/AdvHDLang.dll` | the game's language resource file (Simplified Chinese) |

Nothing else is changed: no `AdvHD.exe`, no game data archives, no registry writes,
no save files.

## Coexistence with other patches

Fully independent of this game's
[content restoration patch](https://github.com/Madao-1639/If_My_Heart_Had_Wings_Flight_Diary_Content_Restoration_Patch);
install both in **any order**.

---

## How it is fixed

Stop the engine from **naming any audio device** — flip the "skip this candidate if
it doesn't match" conditional in the matching loop to skip unconditionally. Every
candidate is then skipped, the engine binds no renderer at all, and movie audio is
left to DirectShow to pick a playback device.

The host exe is not touched: the engine loads `AdvHDLang.dll` (a language resource
DLL) itself, so the in-memory rewrite happens from its load entry point.

Before writing, the target pattern is **verified byte-for-byte**; any mismatch means
nothing is changed. Engine 1.99a and later, already fixed upstream, have a different
shape and are left untouched, so there is no risk of double-patching.

As a result, the engine **no longer binds movie audio to a named device**; DirectShow
picks the device, and the launcher's "audio output device" selection no longer
affects movie audio.

## Engine version background

This "enumerate audio renderers → match by device name → bind" mechanism has existed
since AdvHD **1.72c**. This game uses **1.94**, which has no fallback at all: once a
match succeeds and the bound device is unusable on Windows 10, the audio track is
dropped outright. Only in **1.99a** was a fallback added: `Default DirectSound Device`,
used when the named match fails.

Measured samples (engine version read from the embedded pdb path literal in each exe):

| Sample | Engine version | Has the enumeration | Has `Default DirectSound Device` |
|---|---|---|---|
| IMHHW Steam | `1.72c` | ✅ | ❌ |
| CROSS†CHANNEL Steam | `1.92a` | ✅ | ❌ |
| **IMHHW FD Steam (this game)** | **`1.94`** | ✅ | ❌ |
| ASFS Steam | `1.99a` | ✅ | ✅ |

The pattern to match also differs between 1.72c (inline comparison loop) and 1.94
(`memcmp`); this patch verifies both shapes — see
[docs/technical-notes.md](docs/technical-notes.md).

## Building

Requires Python 3.10+. Recompiling the stub additionally requires MinGW-w64 (i686).

```bash
python script/build.py      # originals + pinned stub -> dist/, then runs the gate
python script/package.py    # gate -> build ZIP -> extract and byte-compare
```

## Layout

```
resource/original/{,zh-CN/}AdvHDLang.dll   original files (build inputs, read-only)
resource/advhdlang_stub.bin                pinned stub (relocation-free machine code)
resource/README.txt                        end-user notes, shipped in the ZIP
tool/pehot.py                              PE surgery: append code section + set entry point
tool/src/advhdlang_movie_audio.c           stub source (comments carry all constraints)
tool/movie_audio.py                        read-only diagnostic (renderer match + silence inference)
script/{build,check,package}.py            build / gate / package
```

The gate `script/check.py` runs six content-level checks and has been verified
against five negative cases.
