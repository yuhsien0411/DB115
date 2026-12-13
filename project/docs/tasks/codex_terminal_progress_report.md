# 測試終端機進度提示

日期：2026-10-24。需求：甲方要求測試時加入進度條或 `- \ | /` 旋轉圖示。

## 交付

- `tools/terminal_progress.py`：共用 Spinner，以 stderr TTY 與 TERM 判斷是否顯示；每 0.2 秒更新階段及單調時鐘計時，離開區塊時停止執行緒並清除顯示行。
- `run_cell.py`：PG pgbench 暖機／正式期、PG／Redis 統一負載器與 Redis 最後回寫等待加入動畫。
- `redis/crash_test.py`：等待中斷相位、負載停止與 worker 收尾加入動畫。
- `run_matrix.sh`：RUN／EXIT 增加實際指令序號及總數；EXIT 顯示完成百分比，失敗指令計入已執行數。故障測試每次呼叫算一項，摘要另計。
- README、介面、三份模組設計與決策紀錄同步更新；D? 待 PM 編號。

## 驗證

全部通過，未啟動資料庫實驗：

- Python 三個修改模組的語法檢查、`bash -n run_matrix.sh`、兩個 Python CLI 的 `--help`。
- 終端機替身確認四種動畫影格、已用時間、正常／RuntimeError／KeyboardInterrupt 後執行緒停止並清行；非 TTY 與 TERM=dumb 完全沒有動畫輸出或背景執行緒。
- 真實 PTY 確認時間增加到 00:01、stderr 動畫清理；經 `run_tracked` 啟動的替身子行程結束碼 7 原樣保留，stdout JSON 未混入控制碼。
- 在暫存目錄複製矩陣腳本，以替身取代 python3／psql／pgrep；驗證含故障測試 6/6、不含故障測試 4/4、末項 100%、兩項非零結束碼仍正確累計，以及 dry-run 只印原有指令。

工作區當時已有正式矩陣執行，因此未重跑正式或資料庫煙霧實驗，也未停止既有行程。已啟動的 Bash 腳本不會重新載入新增的整批進度；下次啟動完整矩陣即可使用全部顯示功能。
