"""把 docs/對照實驗設計書_題01.md 排成 A4 PDF：題01-C_對照實驗設計書.pdf。

用法（在 project/ 執行）：python3 tools/build_design_doc.py [--src 檔案] [--out 檔案]
只用 matplotlib（容器內沒有 pandoc／LibreOffice）＋系統的 Noto Sans CJK TC。
支援的 Markdown 子集：# 標題、> 副標、::: box 框、## 節、### 小節、段落、
「1. 」編號清單、「- 」項目清單、表格（前一行 <!-- cols: … --> 指定欄寬）、行內 **粗體** 與 `程式碼`。
"""
import argparse
import os
import re

import matplotlib
matplotlib.use("pdf")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager as fm  # noqa: E402
from matplotlib import ft2font  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = "/usr/share/fonts/opentype/noto"
REG, BOLD = f"{FONT_DIR}/NotoSansCJK-Regular.ttc", f"{FONT_DIR}/NotoSansCJK-Bold.ttc"
TC, MONO_TC = 3, 8                      # .ttc 內的 face：Noto Sans CJK TC／Noto Sans Mono CJK TC
FACES = {"r": (REG, TC, "Noto Sans CJK TC", "normal"),
         "b": (BOLD, TC, "Noto Sans CJK TC", "bold"),
         "c": (REG, MONO_TC, "Noto Sans Mono CJK TC", "normal")}

PW, PH = 595.28, 841.89                 # A4（pt）
ML, MR, MT, MB = 36, 36, 30, 36
TW = PW - ML - MR
BODY, CODE, H1, H2, H3, META, FOOT = 10, 10, 15, 11, 10, 10, 10
LEAD = 1.3                              # 行距倍數
ACCENT, INK, MUTED, RULE, SHADE, BOX = "#1d5c63", "#1a1a1a", "#555555", "#9bb5b8", "#e8f0f1", "#f3f7f7"
HEADER_LEFT = "題 01-C｜對照實驗設計書"

for p in (REG, BOLD):
    fm.fontManager.addfont(p)
matplotlib.rcParams["pdf.fonttype"] = 42

_ft, _adv = {}, {}


def width(text, face, size):
    """以字型的 advance 計算字串寬度（pt）。"""
    if face not in _ft:
        path, idx = FACES[face][:2]
        f = ft2font.FT2Font(path, face_index=idx)
        f.set_size(100, 72)
        _ft[face] = f
    f, w = _ft[face], 0.0
    for ch in text:
        key = (face, ch)
        if key not in _adv:
            g = f.load_char(ord(ch))
            _adv[key] = g.linearHoriAdvance / 65536 / 100
        w += _adv[key]
    return w * size


def runs_of(text, base="r"):
    """行內標記 → [(字串, face)]。"""
    out = []
    for part in re.split(r"(\*\*.+?\*\*|`[^`]+`)", text):
        if not part:
            continue
        if part.startswith("**"):
            out.append((part[2:-2], "b"))
        elif part.startswith("`"):
            out.append((part[1:-1], "c"))
        else:
            out.append((part, base))
    return out


WORD = re.compile(r"[A-Za-z0-9_.:/<>()\[\]=+\-'\"%…,#@$*&^|\\{}!?;~]+| +|.", re.S)
NO_START = set("，。、；：）」』％！？,.;:)]%·")
NO_END = set("（「『([")


def tokens(runs):
    """切成不可再拆的片段：英數字詞整段、中文逐字；行首禁則字黏到前一段。"""
    toks = []
    for text, face in runs:
        for m in WORD.finditer(text):
            t = m.group(0)
            if toks and (t[0] in NO_START or (toks[-1][-1][0][-1:] in NO_END)):
                toks[-1].append((t, face))
            else:
                toks.append([(t, face)])
    return toks


def wrap(runs, size, avail, first_avail=None):
    """回傳行的串列；每行是 [(字串, face)]。"""
    lines, cur, cur_w = [], [], 0.0
    cap = first_avail if first_avail is not None else avail
    for tok in tokens(runs):
        tw = sum(width(t, f, CODE if f == "c" else size) for t, f in tok)
        if cur and cur_w + tw > cap and not tok[0][0].isspace():
            lines.append(cur)
            cur, cur_w, cap = [], 0.0, avail
        if not cur and tok[0][0].isspace():
            continue
        cur.extend(tok)
        cur_w += tw
    if cur:
        lines.append(cur)
    out = []
    for ln in lines:  # 合併相鄰同字型片段、去行尾空白
        merged = []
        for t, f in ln:
            if merged and merged[-1][1] == f:
                merged[-1] = (merged[-1][0] + t, f)
            else:
                merged.append((t, f))
        if merged:
            merged[-1] = (merged[-1][0].rstrip(), merged[-1][1])
        out.append(merged)
    return out or [[("", "r")]]


class Doc:
    def __init__(self, out):
        self.pdf = PdfPages(out)
        self.pages = []
        self.new_page()

    def new_page(self):
        self.fig = plt.figure(figsize=(PW / 72, PH / 72))
        self.pages.append(self.fig)
        self.y = PH - MT

    def need(self, h):
        if self.y - h < MB:
            self.new_page()

    def text(self, x, y, s, face, size, color=INK):
        _, _, fam, weight = FACES[face]
        self.fig.text(x / PW, y / PH, s, fontfamily=fam, fontweight=weight,
                      fontsize=CODE if face == "c" and size == BODY else size,
                      color=color, va="baseline", ha="left")

    def line(self, x, y, runs, size, color=INK):
        for s, f in runs:
            if s:
                self.text(x, y, s, f, size, color)
                x += width(s, f, CODE if f == "c" and size == BODY else size)

    def rect(self, x, y, w, h, fc, ec="none", lw=0.6):
        self.fig.add_artist(Rectangle((x / PW, y / PH), w / PW, h / PH, transform=self.fig.transFigure,
                                      facecolor=fc, edgecolor=ec, linewidth=lw))

    def hline(self, x0, x1, y, color=RULE, lw=0.6):
        self.fig.add_artist(plt.Line2D([x0 / PW, x1 / PW], [y / PH, y / PH], color=color, linewidth=lw,
                                       transform=self.fig.transFigure))

    def vline(self, x, y0, y1, color=RULE, lw=0.6):
        self.fig.add_artist(plt.Line2D([x / PW, x / PW], [y0 / PH, y1 / PH], color=color, linewidth=lw,
                                       transform=self.fig.transFigure))

    # ---- 區塊 ----
    def para(self, text, size=BODY, indent=0, hang=None, color=INK, base="r", gap=2):
        lh = size * LEAD
        runs = runs_of(text, base)
        if hang:  # 清單：標記放在 indent，內文縮到 indent+hang_w
            mark, hang_w = hang
            lines = wrap(runs, size, TW - indent - hang_w)
            for i, ln in enumerate(lines):
                self.need(lh)
                self.y -= lh
                if i == 0:
                    self.line(ML + indent, self.y + lh * 0.22, [(mark, "r")], size, color)
                self.line(ML + indent + hang_w, self.y + lh * 0.22, ln, size, color)
        else:
            for ln in wrap(runs, size, TW - indent):
                self.need(lh)
                self.y -= lh
                self.line(ML + indent, self.y + lh * 0.22, ln, size, color)
        self.y -= gap

    def title(self, text):
        self.y -= H1 * 1.2
        self.line(ML, self.y, runs_of(text, "b"), H1, ACCENT)
        self.y -= 7
        self.hline(ML, PW - MR, self.y, ACCENT, 1.4)
        self.y -= 4

    def h2(self, text):
        self.need(H2 * 1.6 + BODY * LEAD * 5)  # 標題後至少留幾行，避免孤立在頁尾
        self.y -= 6 + H2 * 1.25
        self.rect(ML, self.y - 2, 3, H2 + 3, ACCENT)
        self.line(ML + 8, self.y, runs_of(text, "b"), H2, ACCENT)
        self.y -= 5

    def h3(self, text):
        lines = wrap(runs_of(text, "b"), H3, TW)
        self.need(len(lines) * H3 * LEAD + BODY * LEAD * 2)
        self.y -= 4
        for ln in lines:
            self.y -= H3 * LEAD
            self.line(ML, self.y + H3 * LEAD * 0.22, ln, H3, ACCENT)
        self.y -= 1

    def box(self, lines):
        pad, lh = 7, BODY * LEAD
        wrapped = [wrap(runs_of(t), BODY, TW - 2 * pad - (0 if i == 0 else 12)) for i, t in enumerate(lines)]
        h = sum(len(w) for w in wrapped) * lh + 2 * pad - 4
        self.need(h + 6)
        self.y -= 6
        top = self.y
        self.rect(ML, top - h, TW, h, BOX, RULE, 0.6)
        self.rect(ML, top - h, 2.5, h, ACCENT)
        y = top - pad + 2
        for i, w in enumerate(wrapped):
            for ln in w:
                y -= lh
                self.line(ML + pad + (0 if i == 0 else 12), y + lh * 0.25, ln, BODY)
        self.y = top - h - 4

    def table(self, rows, col_frac, size=10):
        lh, pad = size * 1.42, 4
        widths = [TW * f for f in col_frac]
        self.y -= 3

        def layout(row, header):
            cells = [wrap(runs_of(c, "b" if header or j == 0 else "r"), size, w - 2 * pad)
                     for j, (c, w) in enumerate(zip(row, widths))]
            return cells, max(len(c) for c in cells) * lh + 2 * pad - 2

        header = layout(rows[0], True)

        def draw(row_cells, h, header_row):
            top = self.y
            if header_row:
                self.rect(ML, top - h, TW, h, SHADE)
            x = ML
            for j, cell in enumerate(row_cells):
                yy = top - pad + 1
                for ln in cell:
                    yy -= lh
                    self.line(x + pad, yy + lh * 0.26, ln, size, ACCENT if header_row else INK)
                x += widths[j]
            self.hline(ML, PW - MR, top - h)
            x = ML
            for w in widths[:-1]:
                x += w
                self.vline(x, top - h, top)
            self.y = top - h

        self.need(header[1] + 30)
        self.hline(ML, PW - MR, self.y, ACCENT, 1.0)
        draw(*header, True)
        for row in rows[1:]:
            cells, h = layout(row, False)
            if self.y - h < MB:
                self.new_page()
                self.hline(ML, PW - MR, self.y, ACCENT, 1.0)
                draw(*header, True)
            draw(cells, h, False)
        self.hline(ML, PW - MR, self.y, ACCENT, 1.0)
        self.y -= 6

    def close(self):
        n = len(self.pages)
        for i, fig in enumerate(self.pages, 1):
            self.fig = fig
            self.hline(ML, PW - MR, MB - 12, RULE, 0.5)
            self.text(ML, MB - 24, HEADER_LEFT, "r", FOOT, MUTED)
            s = f"{i} / {n}"
            self.text(PW - MR - width(s, "r", FOOT), MB - 24, s, "r", FOOT, MUTED)
            self.pdf.savefig(fig)
            plt.close(fig)
        self.pdf.close()
        return n


def build(src, out):
    lines = open(src, encoding="utf-8").read().splitlines()
    d, i, para = Doc(out), 0, []
    cols = [0.13, 0.43, 0.44]  # 表格欄寬比例；表格前一行可用 <!-- cols: a b c --> 指定

    def flush():
        if para:
            d.para("".join(para))
            para.clear()

    while i < len(lines):
        s = lines[i].rstrip()
        if not s:
            flush()
        elif s.startswith("# "):
            flush(); d.title(s[2:])
        elif s.startswith("> "):
            flush(); d.para(s[2:], META, color=MUTED, gap=2)
        elif s.startswith("::: box"):
            flush()
            j = i + 1
            while lines[j].strip() != ":::":
                j += 1
            d.box([x for x in lines[i + 1:j] if x.strip()])
            i = j
        elif s.startswith("## "):
            flush(); d.h2(s[3:])
        elif s.startswith("### "):
            flush(); d.h3(s[4:])
        elif s.startswith("<!-- cols:"):
            flush()
            cols = [float(x) for x in s[len("<!-- cols:"):].replace("-->", "").split()]
        elif s.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            d.table(rows, cols)
            cols = [0.13, 0.43, 0.44]
            continue
        elif re.match(r"\d+\. ", s):
            flush()
            m = re.match(r"(\d+\. )(.*)", s)
            d.para(m.group(2), hang=(m.group(1).strip(), 14), gap=2)
        elif s.startswith("- "):
            flush(); d.para(s[2:], hang=("•", 10), gap=2)
        elif s.startswith("**") and para == []:
            d.para(s, gap=2)  # 「**預期**：…」這類每行獨立的段落
        else:
            para.append(s)
        i += 1
    flush()
    return d.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(ROOT, "docs", "對照實驗設計書_題01.md"))
    ap.add_argument("--out", default=os.path.join(ROOT, "題01-C_對照實驗設計書.pdf"))
    a = ap.parse_args()
    n = build(a.src, a.out)
    print(f"{a.out}：{n} 頁")
