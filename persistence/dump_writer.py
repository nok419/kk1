#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Set
import uuid

import pandas as pd

from ..models.schemas import ChannelData, CommentData, VideoData


CHANNEL_COLUMNS = [
    "id",
    "channel_id",
    "channel_title",
    "channel_handle",
    "channel_description",
    "subscriber_count",
    "video_count",
    "view_count",
    "uploads_playlist_id",
    "published_at",
    "collected_at",
]

VIDEO_COLUMNS = [
    "id",
    "video_id",
    "channel_id",
    "title",
    "description",
    "published_at",
    "view_count",
    "like_count",
    "comment_count",
    "duration",
    "collected_at",
]

COMMENT_COLUMNS = [
    "id",
    "comment_id",
    "video_id",
    "channel_id",
    "text",
    "author_channel_id",
    "author_display_name",
    "published_at",
    "like_count",
    "reply_count",
    "is_reply",
    "parent_comment_id",
    "collected_at",
]


@dataclass
class DumpWriter:
    base_dir: Path
    channels_file: str
    videos_file: str
    comments_file: str

    def __post_init__(self) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def append_channels(self, channels: Iterable[ChannelData]) -> int:
        records = [self._channel_to_record(channel) for channel in channels]
        return self._append_records(
            self.base_dir / self.channels_file,
            records,
            unique_key="channel_id",
            columns=CHANNEL_COLUMNS,
        )

    def append_videos(self, videos: Iterable[VideoData]) -> int:
        records = [self._video_to_record(video) for video in videos]
        return self._append_records(
            self.base_dir / self.videos_file,
            records,
            unique_key="video_id",
            columns=VIDEO_COLUMNS,
        )

    def append_comments(self, comments: Iterable[CommentData]) -> int:
        records = [self._comment_to_record(comment) for comment in comments]
        return self._append_records(
            self.base_dir / self.comments_file,
            records,
            unique_key="comment_id",
            columns=COMMENT_COLUMNS,
        )

    def _append_records(
        self,
        path: Path,
        records: List[dict],
        unique_key: str,
        columns: Sequence[str],
    ) -> int:
        if not records:
            return 0

        existing_ids = self._load_existing_ids(path, unique_key)
        new_records = [record for record in records if record[unique_key] not in existing_ids]

        if not new_records:
            return 0

        df = pd.DataFrame(new_records, columns=columns)
        write_header = not path.exists()
        df.to_csv(path, mode="a", header=write_header, index=False)
        return len(new_records)

    def _load_existing_ids(self, path: Path, unique_key: str) -> Set[str]:
        if not path.exists():
            return set()
        try:
            df = pd.read_csv(path, usecols=[unique_key], dtype={unique_key: str})
            return set(df[unique_key].dropna().astype(str).tolist())
        except Exception:
            return set()

    def _channel_to_record(self, channel: ChannelData) -> dict:
        return {
            "id": str(uuid.uuid4()),
            "channel_id": channel.channel_id,
            "channel_title": channel.channel_title,
            "channel_handle": channel.channel_handle,
            "channel_description": channel.channel_description,
            "subscriber_count": channel.subscriber_count,
            "video_count": channel.video_count,
            "view_count": channel.view_count,
            "uploads_playlist_id": channel.uploads_playlist_id,
            "published_at": _format_datetime(channel.published_at),
            "collected_at": _format_datetime(channel.collected_at or datetime.utcnow()),
        }

    def _video_to_record(self, video: VideoData) -> dict:
        return {
            "id": str(uuid.uuid4()),
            "video_id": video.video_id,
            "channel_id": video.channel_id,
            "title": video.title,
            "description": video.description,
            "published_at": _format_datetime(video.published_at),
            "view_count": video.view_count,
            "like_count": video.like_count,
            "comment_count": video.comment_count,
            "duration": video.duration,
            "collected_at": _format_datetime(video.collected_at or datetime.utcnow()),
        }

    def _comment_to_record(self, comment: CommentData) -> dict:
        return {
            "id": str(uuid.uuid4()),
            "comment_id": comment.comment_id,
            "video_id": comment.video_id,
            "channel_id": comment.channel_id,
            "text": comment.text,
            "author_channel_id": comment.author_channel_id,
            "author_display_name": comment.author_display_name,
            "published_at": _format_datetime(comment.published_at),
            "like_count": comment.like_count,
            "reply_count": comment.reply_count,
            "is_reply": comment.is_reply,
            "parent_comment_id": comment.parent_comment_id,
            "collected_at": _format_datetime(comment.collected_at or datetime.utcnow()),
        }


def _format_datetime(value: Optional[datetime]) -> Optional[str]:
    if not value:
        return None
    return value.isoformat()
