"""
SQL 示例向量仓储
"""
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from app.entities.sql_example import SQLExample

import uuid
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from app.entities.sql_example import SQLExample


class SQLQdrantRepository:
    """负责 SQL 示例向量集合的创建 写入和基础检索"""
    collection_name = "sql_example_collection"

    def __init__(self, client: AsyncQdrantClient):
        self.client = client

    async def ensure_collection(self, vector_size: int = 1024, recreate: bool = False):
        """确保 SQL 示例向量集合存在，并按当前 Embedding 维度初始化"""
        exists = await self.client.collection_exists(self.collection_name)
        if exists and recreate:
            await self.client.delete_collection(self.collection_name)
            exists = False
        if not exists:
            await self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            )

    async def upsert(self, examples: list[SQLExample], embeddings: list[list[float]]):
        """提交 upsert SQL 示例向量点"""
        points: list[PointStruct] = [
            PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_DNS, example.id)), vector=embedding, payload=example.model_dump())
            for example, embedding in zip(examples, embeddings)
        ]
        await self.client.upsert(collection_name=self.collection_name, points=points)

    async def search(
        self, embedding: list[float], score_threshold: float = 0.6, limit: int = 4
    ) -> list[SQLExample]:
        """按向量相似度检索 SQL 示例，并还原为 SQLExample 实体"""
        result = await self.client.query_points(
            collection_name=self.collection_name,
            query=embedding,
            score_threshold=score_threshold,
            limit=limit,
        )
        return [SQLExample(**hit.payload) for hit in result.points if hit.payload]