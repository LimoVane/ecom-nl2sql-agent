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
        points = [
            PointStruct(
                # 基于业务 id 生成固定 UUID，保证重复运行脚本时幂等覆盖，不产生脏数据
                id=str(uuid.uuid5(uuid.NAMESPACE_DNS, ex.id)),
                vector=vec,
                payload=ex.model_dump(),
            )
            for ex, vec in zip(examples, embeddings)
        ]
        await self.client.upsert(collection_name=self.collection_name, points=points)

    async def search(
        self, embedding: list[float], score_threshold: float = 0.60, limit: int = 3
    ) -> list[SQLExample]:
        """按向量相似度检索 SQL 示例，并还原为 SQLExample 实体"""
        result = await self.client.query_points(
            collection_name=self.collection_name,
            query=embedding,
            score_threshold=score_threshold,
            limit=limit,
        )
        return [SQLExample(**hit.payload) for hit in result.points if hit.payload]

# class SQLQdrantRepository:
#     """负责 SQL 示例向量集合的创建 写入和基础检索"""

#     collection_name = "sql_example_collection"

#     def __init__(self, client: AsyncQdrantClient):
#         self.client = client

#     async def ensure_collection(self):
#         """确保 SQL 示例向量集合存在，并按当前 Embedding 维度初始化"""
#         if not await self.client.collection_exists(self.collection_name):
#             await self.client.create_collection(
#                 collection_name=self.collection_name,
#                 vectors_config=VectorParams(
#                     # 向量维度统一
#                     size=app_config.qdrant.embedding_size, distance=Distance.COSINE
#                 ),
#             )

#     async def upsert(
#             self,
#             ids: list[str],
#             embeddings: list[list[float]],
#             payloads: list[dict],
#             batch_size: int = 10,
#     ):
#         """分批 upsert 字段向量点，避免一次提交过多 point"""
#         points: list[PointStruct] = [
#             PointStruct(id=id, vector=embedding, payload=payload)
#             for id, embedding, payload in zip(ids, embeddings, payloads)
#         ]
#         for i in range(0, len(points), batch_size):
#             await self.client.upsert(
#                 collection_name=self.collection_name, points=points[i : i + batch_size]
#             )

#     async def search(
#             self, embedding: list[float], score_threshould: float = 0.6, limit: int = 20
#     ) -> list[SQLExample]:
#         """按向量相似度检索 SQL 示例，并还原为 SQLExample 实体"""
#         result = await self.client.query_points(
#             collection_name=self.collection_name,
#             query=embedding,
#             limit=limit,
#             score_threshold=score_threshould,
#         )
#         return [SQLExample(**point.payload) for point in result.points]