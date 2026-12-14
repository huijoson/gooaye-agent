# Lessons

## 2026-09-24：唯讀盤點的 repository 初始化
- 類別：對 repo 介面的錯誤假設。
- 失敗與訊號：直接呼叫 `EpisodeSourceRepository()`，收到缺少四個必要參數的 TypeError；未修改資料。
- 預防：先閱讀建構子或既有呼叫點；盤點時沿用 `EpisodeNoteSynthesizer().source_repository` 的既定路徑配置。

## 2026-09-24：使用者指定來源替代方案
- 類別：需求理解。使用者要求缺集改以影片語音轉錄。
- 規則：第三方逐字稿未釋出不等於官方內容不可取得；使用者授權 ASR 時採獨立來源標示與可追溯證據，避免仍以原先三方對齊政策阻擋。
- 檢查：確認新筆記與封存標記 ASR，且不虛構第三方來源。

## 2026-09-24：ASR 缺標點造成合成失真
- 類別：對外部文字格式的錯誤假設。
- 訊號：EP694 dry-run 僅有 4 章且集中開場廣告；清理程序將無標點辨識行合併成超長句，抽取器略過正文。
- 預防：ASR 專用分段，使用已確認的 content_start_line 排除開場業配；回歸測試涵蓋後段內容，冷封存與原始 ASR JSON 不受合成前處理影響。

## 2026-09-26：技能驗收須核對描述成本與引用檔案
- 類別：缺少驗證。盤點舊 issues 發現描述超過約 30-token 目標，引用範例 EP690.md 缺少四位數補零且使用 file://。
- 預防：以 tokenizer 實測 frontmatter description；引用範例先檢查實際檔案存在，並採介面支援的 Markdown 路徑。
- Tripwire：搜尋 `file://` 與 `episodes/EP690.md`，用 pathlib 檢查 EP0690.md 存在。

## 2026-09-26：Preview 不產生 Publication 索引
- 類別：對 repo 行為的錯誤假設。全集合成成功，但驗證腳本錯誤要求 Preview 有 _index.md/README.md 而失敗。
- 預防：先讀 `test_synthesize_preview_writes_only_episode_files`；索引驗收改用隔離 publish + verify，不改動既有分層。

## 2026-09-26：官方 RSS 可能回傳快取舊集數
- 類別：對外部來源狀態的錯誤假設。
- 訊號：SoundOn 已有 EP700，但 YouTube RSS 標準 URL 僅 EP699，直接 next() 產生 StopIteration。
- 預防：先列出各 feed 最新 identity；遇到不同步，以 cache-busting query 再查官方 RSS，仍缺資料則安全失敗，不虛構影片 ID。
- Tripwire：匯入前核對 SoundOn / YouTube 相同集數與日期。

## 2026-10-08：Whisper 尾端靜音幻覺
- 類別：外部工具輸出的錯誤假設。
- 訊號：EP703 最後一段為 YouTube 片尾套話且結束時間超過音訊長度，`import_asr_episodes.py` 的時間戳檢查會拒絕。
- 預防：轉錄後先檢查最後數段 end ≤ 音訊長度與內容合理性；只移除明確幻覺段，並在 JSON `postprocessing` 記錄原文與時間。

## 2026-12-11：YouTube RSS 只保留最新 15 集
- 類別：對外部來源狀態的錯誤假設。
- 訊號：EP704–EP706 有公開影片，但已掉出 RSS 範圍，acquirer 退回 Podcast identity，快照被標成 Video-less Episode。
- 預防：補集前先比對 RSS 最舊一集；落後超過 15 集時，以官方頻道頁核對影片 ID 後再提交快照，不把 RSS 缺漏當成影片已下架。

## 2026-12-14：CPU 轉錄環境的相依版本
- 類別：對外部工具的錯誤假設。
- 訊號：faster-whisper 1.2.1 呼叫 `av.open(..., metadata_errors=...)`，PyAV 19 已不接受這個參數；較舊的 PyAV 又沒有 Python 3.13 的預編譯套件。另外，模型以指定 revision 下載後沒有 `main` ref，離線載入時找不到快取。
- 預防：改用 ffmpeg CLI 解碼成 16 kHz 單聲道 PCM 再交給模型，並用 `--revision` 固定模型版本。下載 Hugging Face 模型時設定 `HF_HUB_DISABLE_XET=1`，只需開放 huggingface.co 與 us.aws.cdn.hf.co。SoundOn 音檔會轉址到 filesb.soundon.fm。
