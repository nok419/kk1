#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Dict, Optional

import yaml

if __package__ in (None, ""):
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from mac_pipeline.collectors import YouTubeCollector
from mac_pipeline.models.schemas import ChannelData, CommentData, VideoData
from mac_pipeline.persistence import DumpWriter
from mac_pipeline.target_selector import load_targets
from mac_pipeline.vectorization import VectorizerConfig, vectorize_comments_dump


def load_config(path: Path) -> Dict:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve_path(base_dir: Path, path_value: str) -> Path:
    candidate = Path(path_value).expanduser()
    if candidate.is_absolute():
        return candidate
    return (base_dir / candidate).resolve()


def read_api_key(config: Dict, base_dir: Path) -> str:
    env_key = os.getenv("YOUTUBE_API_KEY")
    if env_key:
        return env_key.strip()

    api_key_file = config["collection"]["api_key_file"]
    path = resolve_path(base_dir, api_key_file)
    with path.open("r", encoding="utf-8") as f:
        api_key = f.read().strip()
    if not api_key:
        raise ValueError("API key is empty")
    return api_key


def _passes_channel_filters(channel: ChannelData, filters: Dict[str, Optional[str]]) -> bool:
    min_subs = filters.get("min_subscriber_count")
    max_subs = filters.get("max_subscriber_count")

    if min_subs is not None and channel.subscriber_count < int(min_subs):
        return False
    if max_subs is not None and channel.subscriber_count > int(max_subs):
        return False
    return True


def run_pipeline(config_path: Path) -> None:
    config = load_config(config_path)
    base_dir = config_path.parent

    api_key = read_api_key(config, base_dir)
    collection_cfg = config.get("collection", {})
    filters_cfg = config.get("filters", {})

    collector = YouTubeCollector(
        api_key=api_key,
        request_pause_seconds=collection_cfg.get("request_pause_seconds", 0.0),
        max_attempts=collection_cfg.get("retry", {}).get("max_attempts", 3),
        backoff_seconds=collection_cfg.get("retry", {}).get("backoff_seconds", 2.0),
    )

    targets = load_targets(config.get("input", {}), base_dir)
    logging.info("loaded_targets", extra={"count": len(targets)})

    output_cfg = config.get("output", {})
    base_output_dir = resolve_path(base_dir, output_cfg.get("base_dir", "data/dump"))
    writer = DumpWriter(
        base_dir=base_output_dir,
        channels_file=output_cfg.get("channels_file", "channels.csv"),
        videos_file=output_cfg.get("videos_file", "videos.csv"),
        comments_file=output_cfg.get("comments_file", "comments.csv"),
    )

    videos_per_channel = int(collection_cfg.get("videos_per_channel", 50))
    sort_by = str(collection_cfg.get("sort_by", "date")).lower()
    if sort_by in ("popular", "popularity", "view_count"):
        sort_by = "popularity"
    else:
        sort_by = "date"
    include_replies = bool(collection_cfg.get("include_replies", False))
    max_comments_per_video = int(collection_cfg.get("max_comments_per_video", 500))
    max_replies_per_thread = int(collection_cfg.get("max_replies_per_thread", 0))
    comment_batch_size = int(collection_cfg.get("comment_batch_size", 500))

    channel_filters = filters_cfg.get("channels", {})
    video_filters = filters_cfg.get("videos", {})
    comment_filters = filters_cfg.get("comments", {})

    for target in targets:
        try:
            channel = collector.get_channel(target.identifier, target.id_type)
            if not channel:
                logging.warning("channel_not_found", extra={"target": target.identifier})
                continue
            if not _passes_channel_filters(channel, channel_filters):
                logging.info("channel_filtered", extra={"channel_id": channel.channel_id})
                continue

            writer.append_channels([channel])

            videos = collector.get_channel_videos(
                channel_id=channel.channel_id,
                uploads_playlist_id=channel.uploads_playlist_id,
                max_videos=videos_per_channel,
                sort_by=sort_by,
                video_filters=video_filters,
            )
            writer.append_videos(videos)

            comment_buffer: list[CommentData] = []
            for video in videos:
                for comment in collector.get_video_comments(
                    video_id=video.video_id,
                    channel_id=channel.channel_id,
                    max_top_level=max_comments_per_video,
                    include_replies=include_replies,
                    max_replies_per_thread=max_replies_per_thread,
                    comment_filters=comment_filters,
                ):
                    comment_buffer.append(comment)
                    if len(comment_buffer) >= comment_batch_size:
                        writer.append_comments(comment_buffer)
                        comment_buffer = []

            if comment_buffer:
                writer.append_comments(comment_buffer)

        except Exception as exc:
            logging.error(
                "channel_processing_failed",
                extra={"target": target.identifier, "error": str(exc)},
            )

    vector_cfg = config.get("vectorization", {})
    if vector_cfg.get("enabled", True):
        comments_path = base_output_dir / output_cfg.get("comments_file", "comments.csv")
        embeddings_path = base_output_dir / vector_cfg.get("embeddings_file", "comment_embeddings.feather")
        vector_config = VectorizerConfig(
            model_name=vector_cfg.get("model_name", "cl-nagoya/ruri-v3-310m"),
            batch_size=int(vector_cfg.get("batch_size", 128)),
            normalize=bool(vector_cfg.get("normalize", True)),
            device=vector_cfg.get("device", "auto"),
        )
        new_count = vectorize_comments_dump(
            comments_path=comments_path,
            embeddings_path=embeddings_path,
            config=vector_config,
            chunk_size=int(vector_cfg.get("chunk_size", 5000)),
        )
        logging.info("vectorization_complete", extra={"new_embeddings": new_count})


def main() -> None:
    parser = argparse.ArgumentParser(description="YouTube comment collection pipeline (mac)")
    parser.add_argument(
        "--config",
        default="config/pipeline_config.yaml",
        help="Path to pipeline config YAML",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(message)s",
    )

    config_path = Path(args.config).expanduser().resolve()
    run_pipeline(config_path)


if __name__ == "__main__":
    main()
