#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Set, Tuple, Union
import csv


@dataclass(frozen=True)
class Target:
    identifier: str
    id_type: str  # "handle" or "channel_id"


def _normalize_identifier(value: str) -> Optional[Target]:
    if not value:
        return None
    raw = value.strip()
    if not raw:
        return None

    lowered = raw.lower()
    if "youtube.com" in lowered:
        if "/channel/" in lowered:
            channel_id = raw.split("/channel/")[-1].split("/")[0].strip()
            if channel_id:
                return Target(channel_id, "channel_id")
        if "/@" in lowered or "youtube.com/@" in lowered:
            handle = raw.split("@")[-1].split("/")[0].strip()
            if handle:
                return Target(f"@{handle}", "handle")

    if raw.startswith("@"):
        return Target(raw, "handle")

    if raw.startswith("UC") and len(raw) >= 10:
        return Target(raw, "channel_id")

    return Target(f"@{raw}", "handle")


def _dedupe_targets(targets: Iterable[Target]) -> List[Target]:
    seen: Set[Tuple[str, str]] = set()
    unique: List[Target] = []
    for target in targets:
        key = (target.identifier, target.id_type)
        if key in seen:
            continue
        seen.add(key)
        unique.append(target)
    return unique


def load_targets(config: dict, base_dir: Path) -> List[Target]:
    targets_cfg = config.get("targets", {})
    mode = targets_cfg.get("mode", "csv")
    modes: Sequence[str]
    if isinstance(mode, (list, tuple)):
        modes = [str(item).strip() for item in mode if str(item).strip()]
    else:
        modes = [str(mode).strip()]

    targets: List[Target] = []
    for entry in modes:
        if entry == "csv":
            targets.extend(_load_targets_from_csv(targets_cfg.get("csv", {}), base_dir))
        elif entry == "ranking":
            targets.extend(_load_targets_from_ranking(targets_cfg.get("ranking", {}), base_dir))
        else:
            raise ValueError(f"Unsupported targets.mode: {entry}")

    overrides = targets_cfg.get("overrides", {})
    for item in overrides.get("add", []) or []:
        target = _normalize_identifier(str(item))
        if target:
            targets.append(target)

    excluded: Set[str] = {str(item).strip() for item in overrides.get("exclude", []) or []}
    if excluded:
        filtered = []
        for target in targets:
            if target.identifier in excluded:
                continue
            filtered.append(target)
        targets = filtered

    return _dedupe_targets(targets)


def _load_targets_from_csv(config: dict, base_dir: Path) -> List[Target]:
    path = config.get("path")
    if not path:
        raise ValueError("targets.csv.path is required when mode=csv")

    resolved = (base_dir / path).expanduser().resolve()
    handle_column = config.get("handle_column", "handle")
    channel_id_column = config.get("channel_id_column", "channel_id")
    url_column = config.get("url_column", "channel_url")

    targets: List[Target] = []
    with resolved.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = [name.strip() for name in reader.fieldnames or []]
        expected = {handle_column, channel_id_column, url_column}

        if not expected.intersection(fieldnames):
            f.seek(0)
            plain_reader = csv.reader(f)
            for row in plain_reader:
                if not row:
                    continue
                raw = row[0].strip()
                target = _normalize_identifier(raw)
                if target:
                    targets.append(target)
            return _dedupe_targets(targets)

        for row in reader:
            raw = (
                (row.get(handle_column) or "").strip()
                or (row.get(channel_id_column) or "").strip()
                or (row.get(url_column) or "").strip()
            )
            target = _normalize_identifier(raw)
            if target:
                targets.append(target)

    return _dedupe_targets(targets)


def _load_targets_from_ranking(config: dict, base_dir: Path) -> List[Target]:
    path = config.get("path")
    if not path:
        raise ValueError("targets.ranking.path is required when mode=ranking")

    resolved = (base_dir / path).expanduser().resolve()
    channel_column = config.get("channel_column", "channel_id")
    handle_column = config.get("handle_column", "handle")
    rank_column = config.get("rank_column", "rank")
    top_n = int(config.get("top_n", 50))
    ascending = bool(config.get("ascending", True))

    rows: List[Tuple[float, str]] = []
    with resolved.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rank_value = row.get(rank_column)
            if rank_value is None or str(rank_value).strip() == "":
                continue
            try:
                rank = float(rank_value)
            except ValueError:
                continue
            raw = (
                (row.get(channel_column) or "").strip()
                or (row.get(handle_column) or "").strip()
            )
            if not raw:
                continue
            rows.append((rank, raw))

    rows.sort(key=lambda item: item[0], reverse=not ascending)
    selected = rows[:top_n] if top_n > 0 else rows
    targets = []
    for _, raw in selected:
        target = _normalize_identifier(raw)
        if target:
            targets.append(target)

    return _dedupe_targets(targets)
