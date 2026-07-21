from pydantic import BaseModel, Field


class TranscriptSegment(BaseModel):
    speaker: str
    start_seconds: float
    end_seconds: float
    text: str


class ActionItem(BaseModel):
    owner: str | None = None
    task: str
    due: str | None = None


class MeetingRecord(BaseModel):
    id: str
    status: str = "completed"
    transcript: list[TranscriptSegment]
    corrected_transcript: str
    summary: str
    action_items: list[ActionItem] = Field(default_factory=list)