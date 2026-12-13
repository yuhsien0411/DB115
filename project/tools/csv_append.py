"""把一列 append 到結果 CSV；欄位以 results/ 底下的範本為準。

既有檔案的表頭若是舊版（例如少了後來新增的 mean_ms、loss_ratio），照舊表頭寫入、
多出的欄位不寫，並在 stderr 警告，不讓已經跑完的那一輪因為表頭不同而沒有紀錄。
新批次的檔案一律用範本的表頭。
"""
import csv
import os
import sys


def append_row(path, template, row):
    with open(template) as f:
        fields = next(csv.reader(f))
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    if not new:
        with open(path, newline="") as f:
            existing = next(csv.reader(f), None)
        if existing and existing != fields:
            dropped = [k for k in fields if k not in existing]
            print(f"警告：{path} 的表頭是舊版，照舊表頭寫入；未寫入的欄位：{', '.join(dropped) or '無'}",
                  file=sys.stderr)
            fields = existing
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)
