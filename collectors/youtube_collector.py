#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Dict, Iterator, List, Optional

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from ..models.schemas import ChannelData, CommentData, VideoData


class YouTubeCollector:
    def __init__(
        self,
        api_key: str,
        request_pause_seconds: float = 0.0,
        max_attempts: int = 3,
        backoff_seconds: float = 2.0,
    ) -> None:
        self.api_key = api_key
        self.request_pause_seconds = max(0.0, float(request_pause_seconds))
        self.max_attempts = max(1, int(max_attempts))
        self.backoff_seconds = max(0.0, float(backoff_seconds))
        self.youtube = build("youtube", "v3", developerKey=api_key, cache_discovery=False)
        self.logger = logging.getLogger(__name__)

    def get_channel(self, identifier: str, id_type: str) -> Optional[ChannelData]:
        if id_type == "handle":
            clean_handle = identifier.lstrip("@")
            request = self.youtube.channels().list(
                part="id,snippet,contentDetails,statistics",
                forHandle=clean_handle,
            )
        elif id_type == "channel_id":
            request = self.youtube.channels().list(
                part="id,snippet,contentDetails,statistics",
                id=identifier,
            )
        else:
            raise ValueError(f"Unsupported id_type: {id_type}")

        response = self._execute(request)
        items = response.get("items", [])
        if not items:
            return None
        return self._parse_channel(items[0], identifier if id_type == "handle" else None)

    def get_channel_videos(
        self,
        channel_id: str,
        uploads_playlist_id: str,
        max_videos: int,
        sort_by: str,
        video_filters: Dict[str, Optional[str]],
    ) -> List[VideoData]:
        video_ids: List[str] = []
        next_page_token = None

        while len(video_ids) < max_videos:
            request = self.youtube.playlistItems().list(
                part="snippet,contentDetails",
                playlistId=uploads_playlist_id,
                maxResults=min(50, max_videos - len(video_ids)),
                pageToken=next_page_token,
            )
            response = self._execute(request)
            for item in response.get("items", []):
                video_id = item["contentDetails"]["videoId"]
                video_ids.append(video_id)

            next_page_token = response.get("nextPageToken")
            if not next_page_token:
                break

        videos: List[VideoData] = []
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i : i + 50]
            request = self.youtube.videos().list(
                part="snippet,contentDetails,statistics",
                id=",".join(batch),
            )
            response = self._execute(request)
            for item in response.get("items", []):
                video = self._parse_video(item, channel_id)
                if _passes_video_filters(video, video_filters):
                    videos.append(video)

        if sort_by == "popularity":
            videos.sort(key=lambda video: video.view_count, reverse=True)
        return videos[:max_videos]

    def get_video_comments(
        self,
        video_id: str,
        channel_id: str,
        max_top_level: int,
        include_replies: bool,
        max_replies_per_thread: int,
        comment_filters: Dict[str, Optional[str]],
    ) -> Iterator[CommentData]:
        collected = 0
        next_page_token = None

        while collected < max_top_level:
            request = self.youtube.commentThreads().list(
                part="snippet",
                videoId=video_id,
                maxResults=min(100, max_top_level - collected),
                pageToken=next_page_token,
                textFormat="plainText",
            )

            try:
                response = self._execute(request)
            except HttpError as exc:
                if "commentsDisabled" in str(exc):
                    self.logger.info("comments_disabled", extra={"video_id": video_id})
                    return
                raise

            for item in response.get("items", []):
                comment = self._parse_top_level_comment(item, video_id, channel_id)
                if _passes_comment_filters(comment, comment_filters):
                    yield comment
                collected += 1

                if include_replies and item["snippet"].get("totalReplyCount", 0) > 0:
                    for reply in self._get_replies(
                        parent_id=item["id"],
                        video_id=video_id,
                        channel_id=channel_id,
                        max_replies=max_replies_per_thread,
                        comment_filters=comment_filters,
                    ):
                        yield reply

                if collected >= max_top_level:
                    break

            next_page_token = response.get("nextPageToken")
            if not next_page_token:
                break

    def _get_replies(
        self,
        parent_id: str,
        video_id: str,
        channel_id: str,
        max_replies: int,
        comment_filters: Dict[str, Optional[str]],
    ) -> Iterator[CommentData]:
        collected = 0
        next_page_token = None

        while collected < max_replies:
            request = self.youtube.comments().list(
                part="snippet",
                parentId=parent_id,
                maxResults=min(100, max_replies - collected),
                pageToken=next_page_token,
                textFormat="plainText",
            )
            response = self._execute(request)

            for item in response.get("items", []):
                reply = self._parse_reply(item, video_id, channel_id, parent_id)
                if _passes_comment_filters(reply, comment_filters):
                    yield reply
                collected += 1
                if collected >= max_replies:
                    break

            next_page_token = response.get("nextPageToken")
            if not next_page_token:
                break

    def _execute(self, request) -> Dict:
        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                response = request.execute()
                if self.request_pause_seconds:
                    time.sleep(self.request_pause_seconds)
                return response
            except HttpError as exc:
                if "quotaExceeded" in str(exc):
                    raise
                last_error = exc
            except Exception as exc:
                last_error = exc

            if attempt < self.max_attempts:
                time.sleep(self.backoff_seconds * attempt)

        if last_error:
            raise last_error
        raise RuntimeError("request failed without exception")

    def _parse_channel(self, item: Dict, handle: Optional[str]) -> ChannelData:
        return ChannelData(
            channel_id=item["id"],
            channel_title=item["snippet"]["title"],
            channel_handle=handle,
            channel_description=item["snippet"].get("description", ""),
            subscriber_count=int(item.get("statistics", {}).get("subscriberCount", 0)),
            video_count=int(item.get("statistics", {}).get("videoCount", 0)),
            view_count=int(item.get("statistics", {}).get("viewCount", 0)),
            uploads_playlist_id=item["contentDetails"]["relatedPlaylists"]["uploads"],
            published_at=_parse_datetime(item["snippet"].get("publishedAt")),
        )

    def _parse_video(self, item: Dict, channel_id: str) -> VideoData:
        stats = item.get("statistics", {})
        snippet = item.get("snippet", {})
        content = item.get("contentDetails", {})

        return VideoData(
            video_id=item["id"],
            channel_id=channel_id,
            title=snippet.get("title", ""),
            description=snippet.get("description", ""),
            published_at=_parse_datetime(snippet.get("publishedAt")),
            view_count=int(stats.get("viewCount", 0) or 0),
            like_count=int(stats.get("likeCount", 0) or 0),
            comment_count=int(stats.get("commentCount", 0) or 0),
            duration=content.get("duration", ""),
        )

    def _parse_top_level_comment(self, item: Dict, video_id: str, channel_id: str) -> CommentData:
        snippet = item["snippet"]["topLevelComment"]["snippet"]
        return CommentData(
            comment_id=item["id"],
            video_id=video_id,
            channel_id=channel_id,
            text=snippet.get("textDisplay", ""),
            author_channel_id=_author_channel_id(snippet),
            author_display_name=snippet.get("authorDisplayName"),
            published_at=_parse_datetime(snippet.get("publishedAt")) or datetime.utcnow(),
            like_count=int(snippet.get("likeCount", 0) or 0),
            reply_count=int(item["snippet"].get("totalReplyCount", 0) or 0),
            is_reply=False,
            parent_comment_id=None,
        )

    def _parse_reply(
        self, item: Dict, video_id: str, channel_id: str, parent_id: str
    ) -> CommentData:
        snippet = item.get("snippet", {})
        return CommentData(
            comment_id=item["id"],
            video_id=video_id,
            channel_id=channel_id,
            text=snippet.get("textDisplay", ""),
            author_channel_id=_author_channel_id(snippet),
            author_display_name=snippet.get("authorDisplayName"),
            published_at=_parse_datetime(snippet.get("publishedAt")) or datetime.utcnow(),
            like_count=int(snippet.get("likeCount", 0) or 0),
            reply_count=0,
            is_reply=True,
            parent_comment_id=parent_id,
        )


def _parse_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _author_channel_id(snippet: Dict) -> str:
    author = snippet.get("authorChannelId", {})
    return author.get("value", "")


def _passes_video_filters(video: VideoData, filters: Dict[str, Optional[str]]) -> bool:
    min_view = filters.get("min_view_count")
    max_view = filters.get("max_view_count")
    min_comments = filters.get("min_comment_count")
    published_after = _parse_datetime(filters.get("published_after"))
    published_before = _parse_datetime(filters.get("published_before"))
    require_comments = bool(filters.get("require_comments", False))

    if min_view is not None and video.view_count < int(min_view):
        return False
    if max_view is not None and video.view_count > int(max_view):
        return False
    if min_comments is not None and video.comment_count < int(min_comments):
        return False
    if require_comments and video.comment_count <= 0:
        return False
    if published_after and video.published_at and video.published_at < published_after:
        return False
    if published_before and video.published_at and video.published_at > published_before:
        return False
    return True


def _passes_comment_filters(comment: CommentData, filters: Dict[str, Optional[str]]) -> bool:
    min_like = filters.get("min_like_count")
    min_length = filters.get("min_length")

    if min_like is not None and comment.like_count < int(min_like):
        return False
    if min_length is not None and len(comment.text or "") < int(min_length):
        return False
    return True
