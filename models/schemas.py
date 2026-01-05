#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Data Models and Schemas

データベースとAPIレスポンスのための型定義。
pydanticを使用してバリデーションと型安全性を確保。

Version: 1.0.0
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict
from uuid import UUID

# チャンネルデータモデル
class ChannelData(BaseModel):
    """YouTubeチャンネルのデータモデル"""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    channel_id: str = Field(..., description="YouTubeチャンネルID")
    channel_title: str = Field(..., max_length=500, description="チャンネル名")
    channel_handle: Optional[str] = Field(None, max_length=255, description="チャンネルハンドル(@付き)")
    channel_description: Optional[str] = Field(None, description="チャンネル説明")
    subscriber_count: int = Field(default=0, ge=0, description="登録者数")
    video_count: int = Field(default=0, ge=0, description="動画数")
    view_count: int = Field(default=0, ge=0, description="総視聴回数")
    uploads_playlist_id: str = Field(..., description="アップロードプレイリストID")
    published_at: Optional[datetime] = Field(None, description="チャンネル作成日時")
    
    # メタデータ
    job_id: Optional[UUID] = Field(None, description="収集ジョブID")
    collected_at: Optional[datetime] = Field(default_factory=datetime.now, description="収集日時")

# 動画データモデル
class VideoData(BaseModel):
    """YouTube動画のデータモデル"""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    video_id: str = Field(..., description="YouTube動画ID")
    channel_id: str = Field(..., description="チャンネルID")
    title: str = Field(..., max_length=1000, description="動画タイトル")
    description: Optional[str] = Field(None, description="動画説明")
    published_at: Optional[datetime] = Field(None, description="公開日時")
    view_count: int = Field(default=0, ge=0, description="視聴回数")
    like_count: int = Field(default=0, ge=0, description="高評価数")
    comment_count: int = Field(default=0, ge=0, description="コメント数")
    duration: Optional[str] = Field(None, max_length=50, description="動画長（ISO 8601形式）")
    
    # メタデータ
    job_id: Optional[UUID] = Field(None, description="収集ジョブID")
    collected_at: Optional[datetime] = Field(default_factory=datetime.now, description="収集日時")

# コメントデータモデル
class CommentData(BaseModel):
    """YouTubeコメントのデータモデル"""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    comment_id: str = Field(..., description="コメントID")
    video_id: str = Field(..., description="動画ID")
    channel_id: str = Field(..., description="チャンネルID")
    text: str = Field(..., description="コメント本文")
    author_channel_id: str = Field(..., description="コメント投稿者のチャンネルID")
    author_display_name: Optional[str] = Field(None, max_length=500, description="投稿者表示名")
    published_at: datetime = Field(..., description="投稿日時")
    like_count: int = Field(default=0, ge=0, description="高評価数")
    reply_count: int = Field(default=0, ge=0, description="返信数")
    is_reply: bool = Field(default=False, description="返信コメントかどうか")
    parent_comment_id: Optional[str] = Field(None, description="親コメントID")
    
    # メタデータ
    job_id: Optional[UUID] = Field(None, description="収集ジョブID")
    collected_at: Optional[datetime] = Field(default_factory=datetime.now, description="収集日時")

# コメント埋め込みモデル
class CommentEmbedding(BaseModel):
    """コメント埋め込みベクトルのデータモデル"""
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    comment_id: str = Field(..., description="コメントID")
    embedding_model: str = Field(..., max_length=255, description="使用したモデル名")
    embedding_dim: int = Field(..., gt=0, description="埋め込み次元数")
    embedding: bytes = Field(..., description="埋め込みベクトル（バイナリ）")
    created_at: Optional[datetime] = Field(default_factory=datetime.now, description="作成日時")

# 収集ジョブモデル
class CollectionJob(BaseModel):
    """データ収集ジョブのモデル"""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    job_id: UUID = Field(..., description="ジョブID")
    job_name: str = Field(..., max_length=255, description="ジョブ名")
    status: str = Field(default="pending", pattern="^(pending|running|completed|failed)$")
    started_at: Optional[datetime] = Field(None, description="開始日時")
    completed_at: Optional[datetime] = Field(None, description="完了日時")
    config: Dict[str, Any] = Field(..., description="ジョブ設定")
    progress: Dict[str, Any] = Field(default_factory=dict, description="進捗情報")
    error_message: Optional[str] = Field(None, description="エラーメッセージ")
    created_at: Optional[datetime] = Field(default_factory=datetime.now, description="作成日時")
    updated_at: Optional[datetime] = Field(default_factory=datetime.now, description="更新日時")

# 収集パラメータモデル
class CollectionParams(BaseModel):
    """データ収集のパラメータ"""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    input_type: str = Field(..., pattern="^(handles|playlist)$", description="入力タイプ")
    sources: List[str] = Field(..., min_length=1, description="ソースリスト（ハンドルまたはプレイリスト）")
    videos_per_channel: int = Field(default=50, ge=1, le=500, description="チャンネルあたりの動画数")
    sort_by: str = Field(default="date", pattern="^(date|popularity)$", description="ソート順")
    comment_limit_per_video: int = Field(default=1000, ge=0, le=10000, description="動画あたりの最大コメント数")
    date_range: Optional[Dict[str, Optional[str]]] = Field(None, description="日付範囲フィルタ")

# バッチ処理用モデル
class BatchResult(BaseModel):
    """バッチ処理結果のモデル"""
    success_count: int = Field(default=0, ge=0, description="成功件数")
    failure_count: int = Field(default=0, ge=0, description="失敗件数")
    skipped_count: int = Field(default=0, ge=0, description="スキップ件数")
    errors: List[Dict[str, Any]] = Field(default_factory=list, description="エラー詳細")
    
    def add_success(self):
        """成功カウントを増やす"""
        self.success_count += 1
    
    def add_failure(self, error_detail: Dict[str, Any]):
        """失敗カウントを増やし、エラー詳細を記録"""
        self.failure_count += 1
        self.errors.append(error_detail)
    
    def add_skipped(self):
        """スキップカウントを増やす"""
        self.skipped_count += 1
    
    @property
    def total_count(self) -> int:
        """総処理件数を返す"""
        return self.success_count + self.failure_count + self.skipped_count
