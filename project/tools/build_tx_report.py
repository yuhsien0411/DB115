"""把 docs/交易實驗報告_題01.md 排成 A4 PDF：題01-C_交易實驗報告.pdf（說明書五.8）。

用法（在 project/ 執行）：python3 tools/build_tx_report.py --data tx/out/<批次> [--src 檔案] [--out 檔案]
沿用 tools/build_design_doc.py 的排版（matplotlib＋Noto Sans CJK TC，所有字級 ≥ 10 pt），另外支援：
  ``` … ```                          等寬程式碼／原始輸出區塊（自動換行，續行縮排）
  <!-- md: {DATA}/summary.md#名稱 -->  把 tx/summarize.py 產生的某一段 Markdown（表格）直接放進來
  <!-- raw: {DATA}/檔名 -->            把原始輸出檔整份放進等寬區塊（附錄用）
  <!-- pagebreak -->                   換頁
{DATA} 會換成 --data 的路徑；報告裡的表格與附錄因此永遠和該批次的檔案一致。
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_design_doc as bdd  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.rcParams["text.parse_math"] = False  # 原始輸出裡有 $，不能被當成數學式
bdd.HEADER_LEFT = "題 01-C｜交易實驗報告"
ROOT = bdd.ROOT
CODE_LEAD = 1.22


def missing_glyphs(text):
    from matplotlib import ft2font
    out = set()
    fonts = [ft2font.FT2Font(bdd.REG, face_index=i) for i in (bdd.TC, bdd.MONO_TC)]
    for ch in set(text):
        if ch.isprintable() and not ch.isspace() and all(f.get_char_index(ord(ch)) == 0 for f in fonts):
            out.add(ch)
    return out


class Doc(bdd.Doc):
    png_dir = None

    def close(self):
        if self.png_dir:  # 檢查版面用：每頁另存 PNG（容器裡沒有 PDF 轉圖工具）
            os.makedirs(self.png_dir, exist_ok=True)
            save = self.pdf.savefig

            def both(fig, _n=[0]):
                _n[0] += 1
                fig.savefig(os.path.join(self.png_dir, f"p{_n[0]:02d}.png"), dpi=110)
                save(fig)
            self.pdf.savefig = both
        return super().close()

    def code(self, lines, size=bdd.CODE):
        lh = size * CODE_LEAD
        pad = 4
        avail = bdd.TW - 2 * pad
        self.y -= 2
        for raw in lines:
            raw = raw.expandtabs(4).rstrip()
            pieces, cur, first = [], "", True
            for ch in raw:
                lim = avail if first else avail - bdd.width("    ", "c", size)
                if bdd.width(cur + ch, "c", size) > lim:
                    pieces.append(cur)
                    cur, first = ch, False
                else:
                    cur += ch
            pieces.append(cur)
            for i, p in enumerate(pieces):
                self.need(lh)
                self.rect(bdd.ML, self.y - lh, bdd.TW, lh, bdd.BOX)
                self.y -= lh
                x = bdd.ML + pad + (bdd.width("    ", "c", size) if i else 0)
                if p:
                    self.text(x, self.y + lh * 0.26, p, "c", size)
        self.y -= 6


def expand(lines, data):
    """展開 md／raw 引入，raw 變成 ``` 區塊。"""
    out = []
    for s in lines:
        m = re.match(r"\s*<!--\s*(md|raw):\s*(\S+)\s*-->", s)
        if not m:
            out.append(s)
            continue
        kind, ref = m.group(1), m.group(2).replace("{DATA}", data)
        path, _, sec = ref.partition("#")
        if not os.path.exists(path):
            out += [f"**【缺檔：{os.path.relpath(path, ROOT)}】**", ""]
            continue
        text = open(path, encoding="utf-8").read().splitlines()
        if kind == "raw":
            out += ["```"] + [ln.replace("```", "'''") for ln in text] + ["```"]
            continue
        if sec:
            try:
                i = text.index(f"<!-- section: {sec} -->")
            except ValueError:
                out += [f"**【{os.path.basename(path)} 沒有 {sec} 這一段】**", ""]
                continue
            j = next((k for k in range(i + 1, len(text)) if text[k].startswith("<!-- section:")), len(text))
            text = text[i + 1:j]
        out += [t for t in text if not t.startswith("<!-- 由 ")]
    return out


def build(src, out, data):
    lines = expand(open(src, encoding="utf-8").read().splitlines(), data)
    miss = missing_glyphs("\n".join(lines))
    if miss:
        print(f"警告：字型缺字 {''.join(sorted(miss))}（PDF 會顯示成方框）")
    d, i, para = Doc(out), 0, []
    default_cols = [0.13, 0.43, 0.44]
    cols = default_cols

    def flush():
        if para:
            d.para("".join(para))
            para.clear()

    while i < len(lines):
        s = lines[i].rstrip()
        if s.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            d.code(lines[i + 1:j])
            i = j + 1
            continue
        if not s:
            flush()
        elif s.startswith("<!-- pagebreak"):
            flush()
            d.new_page()
        elif s.startswith("# "):
            flush(); d.title(s[2:])
        elif s.startswith("> "):
            flush(); d.para(s[2:], bdd.META, color=bdd.MUTED, gap=2)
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
        elif s.startswith("<!--"):
            flush()  # 其他註解（給組員看的提醒）不排進 PDF
            while "-->" not in lines[i]:
                i += 1
        elif s.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            if len(cols) != len(rows[0]):
                cols = [1 / len(rows[0])] * len(rows[0])
            d.table(rows, cols)
            cols = default_cols
            continue
        elif re.match(r" {2,}- ", s):  # 編號清單底下的子項目
            flush(); d.para(s.strip()[2:], indent=14, hang=("–", 10), gap=2)
        elif re.match(r" {2,}\S", s) and not para:  # 編號清單底下的段落
            flush(); d.para(s.strip(), indent=14, gap=2)
        elif re.match(r"\d+\. ", s):
            flush()
            m = re.match(r"(\d+\. )(.*)", s)
            d.para(m.group(2), hang=(m.group(1).strip(), 14), gap=2)
        elif s.startswith("- "):
            flush(); d.para(s[2:], hang=("•", 10), gap=2)
        elif s.startswith("**") and para == []:
            if s.startswith("**表"):  # 表的標題：和下面的表格放在同一頁
                d.need(bdd.BODY * bdd.LEAD + 70)
            d.para(s, gap=2)
        else:
            para.append(s)
        i += 1
    flush()
    return d.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="tx/out/<批次>（含 summary.md 與各原始輸出）")
    ap.add_argument("--src", default=os.path.join(ROOT, "docs", "交易實驗報告_題01.md"))
    ap.add_argument("--out", default=os.path.join(ROOT, "題01-C_交易實驗報告.pdf"))
    ap.add_argument("--png", help="另外把每頁存成 PNG 到這個資料夾（檢查版面用）")
    a = ap.parse_args()
    Doc.png_dir = a.png
    n = build(a.src, a.out, os.path.normpath(a.data))
    print(f"{a.out}：{n} 頁（資料：{a.data}）")
