# Meeting Scribe

本地优先的会议语音转文本与纪要系统。它用 `Qwen/Qwen3-ASR-1.7B` 转写音频，使用
`pyannote.audio` 区分说话人，并通过 MiniCPM5 进行错别字、语义检查和会议纪要整理。

## 快速开始

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

访问 `http://127.0.0.1:8000`，上传 `wav`、`mp3`、`m4a`、`flac` 或 `ogg` 音频。

## 模型与硬件

- 默认 ASR 模型：`Qwen/Qwen3-ASR-1.7B`；通过 `QWEN_ASR_MODEL` 修改。
- MiniCPM5 模型由 `MINICPM_MODEL` 设置。模型仓库需兼容 Hugging Face 的 `chat` 接口。
- 说话人分离需要在 Hugging Face 接受 `pyannote/speaker-diarization-3.1` 的使用条款，并设置
	`HF_TOKEN`。没有令牌时，服务会将整段音频作为单一发言人处理。
- 音频转换和切片依赖系统的 `ffmpeg`。GPU 建议设置 `DEVICE=cuda` 与 `TORCH_DTYPE=bfloat16`。

模型在第一次上传时才加载，以避免服务启动时占满显存。生产部署时请把 `DATA_DIR` 指向持久化磁盘。

## 接口

`POST /api/meetings` 接收字段 `audio`，返回校对后的逐字稿、会议摘要和行动项；`GET /api/meetings/{id}`
读取已完成的会议记录。