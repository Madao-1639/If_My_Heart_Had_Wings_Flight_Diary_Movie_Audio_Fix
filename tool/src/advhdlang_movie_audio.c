/* AdvHDLang.dll 热补丁桩 —— 修「影片无声」（FD 1.94 等缺失上游分支的版本）
 *
 * 原理：引擎 CMovieLayer 按精确名匹配选 DirectShow 音频渲染器
 *       （"DirectSound: " + AudioDevice）。这种具名 DirectSound 渲染器在
 *       Win10 上不收音频，RenderFile 返回 VFW_S_AUDIO_NOT_RENDERED，
 *       音频引脚被整个丢掉 => 影片无声。
 *       把前缀比较后的 jne 改成 jmp，让所有候选都被跳过，
 *       RenderFile 自行选择设备 => 有声。效果等同上游 1.99a 的修法。
 *
 * 关键实现约束（均为实机踩出来的，改动前先读 doc/engine-mechanics.md）：
 *   * DllMain 里 **不能用 VirtualProtect 改宿主页**（实测必崩，DLL 加载失败）
 *     —— 改用 WriteProcessMemory，它内部自行处理页保护
 *   * CreateFileA / CreateThread 在 DllMain 里不可用（loader lock）
 *   * 追加节是 PAGE_EXECUTE_WRITECOPY，直接写会 COW 失败
 *   * 代码必须零重定位（原件无 .reloc 节）
 *   * 导出名比较一律逐字符 + NUL，不能按 4 字节分组
 *   * AddressOfNameOrdinals 是 u16 数组
 *
 * 定位（不写死 RVA，FD 加壳且各版本不同）：
 *   宿主基址 = PEB+0x08
 *   kernel32 = PEB->Ldr(+0x0C)->InInitOrder(+0x1C) 走 2 步，取 cur[2]
 *   .rdata 找 L"DirectSound: " -> .text 找其 VA 的 4 字节出现 = ref
 *   形态① 1.72c: b[4..8)=0F 43 4D D8, b[8..11)=66 8B 01, b[11..14)=66 3B 02
 *   形态② 1.94 : b[4]=E8, b[9..12)=83 C4 04, b[12..14)=85 C0
 *   两者 jne 都在 ref+14，值 0x75 -> 改 0xEB；任何不符 => 什么都不改
 */
typedef unsigned int u32;
typedef void *handle_t;
typedef int (__stdcall *PFN)(void *, void *, const void *, u32, u32 *);

#define PROC_SELF ((void *)(long)-1)   /* GetCurrentProcess */          /* GetCurrentProcess 伪句柄 */

static void *kmod(u32 *peb)
{
    u32 *ldr, *cur;
    int i;
    if (!peb) return 0;
    ldr = (u32 *)peb[0x0C / 4];
    if (!ldr) return 0;
    cur = (u32 *)ldr[0x1C / 4];
    if (!cur) return 0;
    for (i = 0; i < 2; ++i) cur = (u32 *)cur[0];
    if (!cur) return 0;
    return (void *)cur[2];                     /* cur 已含 +0x10 => cur[2] = entry+0x18 = DllBase */
}

/* 纯立即数比较，避免任何 .rdata 引用 */
static int is_wpm(const char *p)
{
    return p[0]=='W'&&p[1]=='r'&&p[2]=='i'&&p[3]=='t'&&p[4]=='e'&&p[5]=='P'&&
           p[6]=='r'&&p[7]=='o'&&p[8]=='c'&&p[9]=='e'&&p[10]=='s'&&p[11]=='s'&&
           p[12]=='M'&&p[13]=='e'&&p[14]=='m'&&p[15]=='o'&&p[16]=='r'&&p[17]=='y'&&
           p[18]==0;
}

static void *find_wpm(unsigned char *b)
{
    u32 lfan, er, *exp, nf, nn, *fn, *nm, j;
    const unsigned short *od;
    if (!b) return 0;
    lfan = *(u32 *)(b + 0x3C);
    er = *(u32 *)(b + lfan + 0x78);
    if (!er) return 0;
    exp = (u32 *)(b + er);
    nf = exp[5]; nn = exp[6];
    if (nn > 65536 || nf > 65536) return 0;
    fn = (u32 *)(b + exp[7]);
    nm = (u32 *)(b + exp[8]);
    od = (const unsigned short *)(b + exp[9]);
    for (j = 0; j < nn; ++j) {
        u32 o;
        if (!is_wpm((const char *)(b + nm[j]))) continue;
        o = od[j];
        if (o >= nf) return 0;
        return (void *)(b + fn[o]);
    }
    return 0;
}

__attribute__((stdcall)) int stub_dllmain(handle_t inst, u32 reason, void *reserved)
{
    u32 *peb;
    unsigned char *h, *b;
    u32 lfan, nsec, sizeopt, sec, img, i;
    u32 rlo = 0, rhi = 0, tlo = 0, thi = 0;
    u32 ds = 0, ref = 0;
    int form = 0;
    PFN wpm;
    u32 written = 0;

    (void)inst; (void)reserved;
    if (reason != 1) return 1;

    __asm__ volatile ("movl %%fs:0x30, %0" : "=r"(peb));
    if (!peb) return 1;
    h = (unsigned char *)peb[0x08 / 4];          /* ImageBaseAddress */
    if (!h) return 1;
    b = (unsigned char *)kmod(peb);
    if (!b) return 1;

    /* 段表 */
    lfan = *(u32 *)(h + 0x3C);
    if (lfan > 0x1000) return 1;
    nsec = *(unsigned short *)(h + lfan + 6);
    sizeopt = *(unsigned short *)(h + lfan + 20);
    img = *(u32 *)(h + lfan + 24 + 56);
    sec = lfan + 24 + sizeopt;
    if (nsec == 0 || nsec > 96) return 1;

    for (i = 0; i < nsec; ++i) {
        unsigned char *s = h + sec + i * 40;
        u32 vs = *(u32 *)(s + 8), va = *(u32 *)(s + 12), rs = *(u32 *)(s + 16);
        u32 sp = va + (vs > rs ? vs : rs);
        if (s[0]=='.'&&s[1]=='r'&&s[2]=='d'&&s[3]=='a') { rlo = va; rhi = sp; }
        if (s[0]=='.'&&s[1]=='t'&&s[2]=='e'&&s[3]=='x') { tlo = va; thi = sp; }
    }
    if (!rlo || !tlo) return 1;
    if (thi > img) thi = img;
    if (rhi <= rlo || thi <= tlo) return 1;

    /* 1) .rdata 找 L"DirectSound: " */
    for (i = rlo; i + 30 <= rhi; i += 2) {
        const unsigned short *w = (const unsigned short *)(h + i);
        if (w[0]=='D'&&w[1]=='i'&&w[2]=='r'&&w[3]=='e'&&w[4]=='c'&&w[5]=='t'&&
            w[6]=='S'&&w[7]=='o'&&w[8]=='u'&&w[9]=='n'&&w[10]=='d'&&w[11]==':'&&
            w[12]==' '&&w[13]==0) { ds = (u32)(unsigned long)h + i; break; }
    }
    if (!ds) return 1;

    /* 2) .text 找该 VA 的 4 字节出现 */
    {
        unsigned char b0 = (unsigned char)(ds & 0xFF);
        unsigned char b1 = (unsigned char)((ds >> 8) & 0xFF);
        unsigned char b2 = (unsigned char)((ds >> 16) & 0xFF);
        unsigned char b3 = (unsigned char)((ds >> 24) & 0xFF);
        for (i = tlo; i + 4 <= thi; ++i) {
            const unsigned char *p = h + i;
            if (p[0]==b0&&p[1]==b1&&p[2]==b2&&p[3]==b3) {
                ref = (u32)(unsigned long)h + i; break;
            }
        }
    }
    if (!ref) return 1;

    /* 3) 形态校验 */
    {
        unsigned char *q = (unsigned char *)(unsigned long)(ref - 1);
        if (q[0] != 0xBA) return 1;
        q = (unsigned char *)(unsigned long)ref;
        if (q[4]==0x0F&&q[5]==0x43&&q[6]==0x4D&&q[7]==0xD8&&
            q[8]==0x66&&q[9]==0x8B&&q[10]==0x01&&
            q[11]==0x66&&q[12]==0x3B&&q[13]==0x02) form = 1;
        else if (q[4]==0xE8&&q[9]==0x83&&q[10]==0xC4&&q[11]==0x04&&
                 q[12]==0x85&&q[13]==0xC0) form = 2;
        if (!form) return 1;
        if (q[14] != 0x75) return 1;
    }

    /* 4) WriteProcessMemory 打补丁 */
    wpm = (PFN)find_wpm(b);
    if (!wpm) return 1;
    {
        unsigned char eb = 0xEB;
        void *target = (void *)(unsigned long)(ref + 14);
        if (!wpm(PROC_SELF, target, &eb, 1, &written)) return 1;
        if (written != 1) return 1;
    }
    return 1;
}
