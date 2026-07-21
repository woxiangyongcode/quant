import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.pipeline import get_meeting_service
from app.schemas import MeetingRecord

app = FastAPI(title="Meeting Scribe", version="0.1.0")
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse("app/static/index.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/meetings", response_model=MeetingRecord)
def create_meeting(audio: UploadFile = File(...)) -> MeetingRecord:
    settings = get_settings()
    suffix = Path(audio.filename or "audio.wav").suffix.lower()
    if suffix not in {".wav", ".mp3", ".m4a", ".flac", ".ogg"}:
        raise HTTPException(415, "仅支持 wav、mp3、m4a、flac、ogg 格式。")
    with NamedTemporaryFile(suffix=suffix, delete=False) as temporary:
        shutil.copyfileobj(audio.file, temporary)
        source = Path(temporary.name)
    if source.stat().st_size > settings.max_upload_mb * 1024 * 1024:
        source.unlink(missing_ok=True)
        raise HTTPException(413, f"音频不能超过 {settings.max_upload_mb} MB。")
    try:
        return get_meeting_service().process(source)
    finally:
        source.unlink(missing_ok=True)


@app.get("/api/meetings/{meeting_id}", response_model=MeetingRecord)
def get_meeting(meeting_id: str) -> MeetingRecord:
    path = get_settings().data_dir / meeting_id / "record.json"
    if not path.is_file():
        raise HTTPException(404, "会议记录不存在。")
    return MeetingRecord.model_validate_json(path.read_text(encoding="utf-8"))