#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Set

import numpy as np
import pandas as pd
import torch
from sentence_transformers import SentenceTransformer
import pyarrow.feather as feather


@dataclass
class VectorizerConfig:
    model_name: str
    batch_size: int
    normalize: bool
    device: str


class CommentVectorizer:
    def __init__(self, config: VectorizerConfig) -> None:
        self.model_name = config.model_name
        self.batch_size = config.batch_size
        self.normalize = config.normalize
        self.device = self._resolve_device(config.device)
        self.model = SentenceTransformer(self.model_name, device=self.device)
        self.embedding_dim = self.model.get_sentence_embedding_dimension()

    def _resolve_device(self, device: str) -> str:
        if device == "auto":
            return "cuda" if torch.cuda.is_available() else "cpu"
        return device

    def encode_texts(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.embedding_dim), dtype=np.float32)

        processed_texts: List[str] = []
        empty_indices: List[int] = []
        for idx, text in enumerate(texts):
            if text and isinstance(text, str) and text.strip():
                processed_texts.append(text)
            else:
                empty_indices.append(idx)
                processed_texts.append(" ")

        embeddings = self.model.encode(
            processed_texts,
            batch_size=self.batch_size,
            show_progress_bar=True,
            normalize_embeddings=self.normalize,
            convert_to_numpy=True,
        )

        if empty_indices:
            zero_vec = np.zeros(self.embedding_dim, dtype=np.float32)
            for idx in empty_indices:
                embeddings[idx] = zero_vec

        return embeddings


class EmbeddingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load_existing(self) -> pd.DataFrame:
        if not self.path.exists():
            return pd.DataFrame()
        return feather.read_feather(self.path)

    def write(self, df: pd.DataFrame) -> None:
        feather.write_feather(df, self.path)


def vectorize_comments_dump(
    comments_path: Path,
    embeddings_path: Path,
    config: VectorizerConfig,
    id_column: str = "comment_id",
    text_column: str = "text",
    chunk_size: int = 5000,
) -> int:
    if not comments_path.exists():
        return 0

    store = EmbeddingsStore(embeddings_path)
    existing_df = store.load_existing()
    existing_ids: Set[str] = set(existing_df[id_column].astype(str).tolist()) if not existing_df.empty else set()

    vectorizer = CommentVectorizer(config)
    new_rows: List[pd.DataFrame] = []
    total_new = 0

    for chunk in pd.read_csv(comments_path, chunksize=chunk_size, dtype={id_column: str, text_column: str}):
        chunk_ids = chunk[id_column].astype(str)
        mask = ~chunk_ids.isin(existing_ids)
        new_chunk = chunk[mask]
        if new_chunk.empty:
            continue

        texts = new_chunk[text_column].fillna("").astype(str).tolist()
        embeddings = vectorizer.encode_texts(texts)

        df_embeddings = pd.DataFrame(
            {
                id_column: new_chunk[id_column].astype(str).tolist(),
                "embedding": [row.tolist() for row in embeddings],
                "embedding_dim": [vectorizer.embedding_dim] * len(new_chunk),
                "model_name": [config.model_name] * len(new_chunk),
                "created_at": [datetime.utcnow().isoformat()] * len(new_chunk),
            }
        )
        new_rows.append(df_embeddings)
        total_new += len(df_embeddings)
        existing_ids.update(df_embeddings[id_column].astype(str).tolist())

    if total_new == 0:
        return 0

    combined = pd.concat([existing_df] + new_rows, ignore_index=True) if not existing_df.empty else pd.concat(new_rows, ignore_index=True)
    combined = combined.drop_duplicates(subset=[id_column], keep="last")
    store.write(combined)
    return total_new
