import uuid
from datetime import datetime, timezone
from pydantic import BaseModel, Field, ConfigDict
from animelab.errors import APIProblem


class PlaybackSelection(BaseModel):
    quality: str = Field(default='HD',max_length=150)
    server: str = Field(default='auto',max_length=4096)
    subtitle: str | None = Field(default='auto',max_length=500)
    audio: str | None = Field(default=None,max_length=500)


class PlaybackOpen(BaseModel):
    taskId: str | None = Field(default=None,max_length=36)
    source: str = Field(default='',max_length=255)
    animeUrl: str = Field(default='',max_length=4096)
    animeName: str = Field(default='',max_length=500)
    episodeNumber: int = Field(default=0,ge=0)
    version: str = Field(default='',max_length=40)


class PlaybackSave(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    sessionId: str = Field(pattern=r'^[0-9a-f]{32}$')
    sequence: int = Field(ge=1,le=2147483647)
    positionSeconds: float = Field(ge=0,le=604800)
    durationSeconds: float = Field(ge=0,le=604800)
    selection: PlaybackSelection = Field(default_factory=PlaybackSelection)
    final: bool = False
    ended: bool = False


class PlaybackState(BaseModel):
    sessionId: str
    source: str
    animeUrl: str
    episodeNumber: int
    version: str
    positionSeconds: float
    durationSeconds: float
    selection: PlaybackSelection


SHORT_VIDEO_NO_RESUME_SECONDS = 180.0
RESUME_EDGE_RESET_SECONDS = 15.0


def effective_resume_position(position_seconds: float, duration_seconds: float) -> float:
    """Return the effective resume timestamp when reopening a video.

    - Videos shorter than 3 minutes (< 180s) never auto-resume (always restart at 0).
    - Videos closed within the first 15s (<= 15s) or within 15s of the end restart at 0.
    """
    pos = float(position_seconds or 0.0)
    dur = float(duration_seconds or 0.0)
    if pos <= 0.0:
        return 0.0
    if dur > 0.0 and dur < SHORT_VIDEO_NO_RESUME_SECONDS:
        return 0.0
    if pos <= RESUME_EDGE_RESET_SECONDS:
        return 0.0
    if dur > 0.0 and (dur - pos) <= RESUME_EDGE_RESET_SECONDS:
        return 0.0
    return pos


class PlaybackService:
    def open(self, body: PlaybackOpen):
        from sqlalchemy import select
        from animelab.db.database import transaction
        from animelab.models.playback import PlaybackProgress
        from animelab.models.download_task import DownloadTaskEntity
        from animelab.models.auto_download import episode_version

        source, url, number, version = body.source,body.animeUrl,body.episodeNumber,episode_version(body.version)
        with transaction() as db:
            # Serialize the read/update pair across browser windows/processes.
            db.connection().exec_driver_sql('BEGIN IMMEDIATE')
            if body.taskId:
                task=db.get(DownloadTaskEntity,body.taskId)
                if not task:
                    from animelab.services.media.local import local_media
                    task=local_media.get(body.taskId)
                if not task: raise APIProblem('playback_task_missing',status=404,category='not_found')
                source = task.source or ''
                url = task.animeUrl or 'task:' + task.id
                number=task.episodeNumber;version=episode_version(task.version)
            if not source or not url:
                raise APIProblem('playback_identity_missing',category='validation')
            row=db.scalar(select(PlaybackProgress).filter_by(source=source,animeUrl=url,episodeNumber=number,version=version))
            if row is None:
                row=PlaybackProgress(source=source,animeUrl=url,episodeNumber=number,version=version)
                db.add(row)
            row.sessionId=uuid.uuid4().hex;row.lastSequence=0
            db.flush()
            position = effective_resume_position(row.positionSeconds, row.durationSeconds)
            return PlaybackState(sessionId=row.sessionId,source=source,animeUrl=url,episodeNumber=number,version=version,
                positionSeconds=position,durationSeconds=row.durationSeconds,selection=PlaybackSelection.model_validate_json(row.selectionJson))

    def save(self, body: PlaybackSave):
        from sqlalchemy import select
        from animelab.db.database import transaction
        from animelab.models.playback import PlaybackProgress

        with transaction() as db:
            db.connection().exec_driver_sql('BEGIN IMMEDIATE')
            row=db.scalar(select(PlaybackProgress).filter_by(sessionId=body.sessionId))
            if row is None or body.sequence <= row.lastSequence:
                return {'success':True,'accepted':False,'reason':'superseded'}
            now=datetime.now(timezone.utc)
            previous=row.updatedAt.replace(tzinfo=timezone.utc) if row.updatedAt.tzinfo is None else row.updatedAt
            selection=body.selection.model_dump_json()
            if not body.final and not body.ended and selection==row.selectionJson and (now-previous).total_seconds()<2:
                return {'success':True,'accepted':False,'reason':'throttled'}
            row.lastSequence=body.sequence
            row.positionSeconds=0 if body.ended else min(body.positionSeconds,body.durationSeconds) if body.durationSeconds else body.positionSeconds
            row.durationSeconds=body.durationSeconds
            row.selectionJson=selection;row.updatedAt=now
            return {'success':True,'accepted':True}


playback_service=PlaybackService()
