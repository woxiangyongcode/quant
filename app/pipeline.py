import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

from app.config import Settings, get_settings
from app.schemas import ActionItem, MeetingRecord, TranscriptSegment


@dataclass(frozen=True)
class AudioSpan:
    speaker: str
    start: float
    end: float


def run_ffmpeg(arguments: list[str]) -> None:
    if not shutil.which("ffmpeg"):
        raise HTTPException(500, "未找到 ffmpeg，请安装后重试。")
    process = subprocess.run(["ffmpeg", "-y", "-v", "error", *arguments], capture_output=True, text=True)
    if process.returncode:
        raise HTTPException(422, f"无法处理音频：{process.stderr.strip()}")


class SpeakerDiarizer:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.pipeline = None

    def segments(self, audio_path: Path) -> list[AudioSpan]:
        if not self.settings.hf_token:
            return [AudioSpan("发言人 1", 0.0, self._duration(audio_path))]
        try:
            from pyannote.audio import Pipeline

            if self.pipeline is None:
                self.pipeline = Pipeline.from_pretrained(
                    "pyannote/speaker-diarization-3.1", token=self.settings.hf_token
                )
                if self.settings.device != "auto":
                    import torch

                    self.pipeline.to(torch.device(self.settings.device))
            diarization = self.pipeline(str(audio_path))
        except Exception as error:
            raise HTTPException(503, f"说话人分离模型不可用：{error}") from error

        names: dict[str, str] = {}
        spans: list[AudioSpan] = []
        for segment, _, label in diarization.itertracks(yield_label=True):
            speaker = names.setdefault(label, f"发言人 {len(names) + 1}")
            spans.append(AudioSpan(speaker, round(segment.start, 2), round(segment.end, 2)))
        return spans or [AudioSpan("发言人 1", 0.0, self._duration(audio_path))]

    @staticmethod
    def _duration(audio_path: Path) -> float:
        process = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
            capture_output=True,
            text=True,
        )
        try:
            return round(float(process.stdout), 2)
        except ValueError as error:
            raise HTTPException(422, "无法读取音频时长。") from error


class QwenAsr:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.model = None

    def transcribe(self, audio_path: Path) -> str:
        try:
            if self.model is None:
                from qwen_asr import Qwen3ASRModel

                self.model = Qwen3ASRModel.from_pretrained(
                    self.settings.qwen_asr_model, device_map=self.settings.device
                )
            result = self.model.transcribe(audio=str(audio_path), language="Chinese")
        except Exception as error:
            raise HTTPException(503, f"Qwen3-ASR 模型不可用：{error}") from error
        return self._text(result)

    @staticmethod
    def _text(result: object) -> str:
        if isinstance(result, str):
            return result.strip()
        if isinstance(result, list) and result:
            return QwenAsr._text(result[0])
        if isinstance(result, dict):
            for key in ("text", "transcription", "content"):
                if key in result:
                    return str(result[key]).strip()
        return str(result).strip()


class MiniCpmEditor:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.model = None
        self.tokenizer = None

    def polish(self, transcript: list[TranscriptSegment]) -> tuple[str, str, list[ActionItem]]:
        source = "\n".join(f"[{item.speaker}] {item.text}" for item in transcript)
        prompt = (
            "你是严谨的中文会议记录编辑。仅依据原文修正明显错别字、口语断句和语义不通处，"
            "不得编造事实。输出严格 JSON：corrected_transcript（保留发言人标签的全文）、"
            "summary（3至5句会议摘要）、action_items（对象数组，含 owner、task、due；未知为 null）。\n\n"
            f"原始逐字稿：\n{source}"
        )
        try:
            response = self._chat(prompt)
            payload = self._json(response)
            actions = [ActionItem.model_validate(item) for item in payload.get("action_items", [])]
            return payload["corrected_transcript"], payload["summary"], actions
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(503, f"MiniCPM5 文本模型不可用或返回格式无效：{error}") from error

    def _chat(self, prompt: str) -> str:
        if self.model is None:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer

            dtype = getattr(torch, self.settings.torch_dtype, torch.bfloat16)
            self.tokenizer = AutoTokenizer.from_pretrained(self.settings.minicpm_model, trust_remote_code=True)
            self.model = AutoModelForCausalLM.from_pretrained(
                self.settings.minicpm_model,
                trust_remote_code=True,
                torch_dtype=dtype,
                device_map=self.settings.device,
            ).eval()
        messages = [{"role": "user", "content": prompt}]
        return self.model.chat(self.tokenizer, messages=messages, temperature=0.1)

    @staticmethod
    def _json(text: str) -> dict:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise ValueError("模型未返回 JSON")
        return json.loads(match.group(0))


class MeetingService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.diarizer = SpeakerDiarizer(settings)
        self.asr = QwenAsr(settings)
        self.editor = MiniCpmEditor(settings)

    def process(self, source: Path) -> MeetingRecord:
        meeting_id = uuid4().hex
        output_dir = self.settings.data_dir / meeting_id
        output_dir.mkdir(parents=True, exist_ok=True)
        audio_path = output_dir / "normalized.wav"
        run_ffmpeg(["-i", str(source), "-ac", "1", "-ar", "16000", str(audio_path)])

        transcript: list[TranscriptSegment] = []
        for index, span in enumerate(self.diarizer.segments(audio_path)):
            clip_path = output_dir / f"segment-{index}.wav"
            run_ffmpeg(["-ss", str(span.start), "-to", str(span.end), "-i", str(audio_path), str(clip_path)])
            text = self.asr.transcribe(clip_path)
            if text:
                transcript.append(TranscriptSegment(
                    speaker=span.speaker, start_seconds=span.start, end_seconds=span.end, text=text
                ))
        if not transcript:
            raise HTTPException(422, "音频中未识别到有效语音。")
        corrected, summary, actions = self.editor.polish(transcript)
        record = MeetingRecord(
            id=meeting_id,
            transcript=transcript,
            corrected_transcript=corrected,
            summary=summary,
            action_items=actions,
        )
        (output_dir / "record.json").write_text(record.model_dump_json(indent=2), encoding="utf-8")
        return record


@lru_cache
def get_meeting_service() -> MeetingService:
    return MeetingService(get_settings())