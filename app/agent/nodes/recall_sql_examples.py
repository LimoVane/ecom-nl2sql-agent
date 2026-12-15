"""
SQL 示例节点
"""

from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.state import DataAgentState
from app.core.log import logger
from app.entities.sql_example import SQLExample

async def recall_sql_examples(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    """召回和用户整句问题语义相关的 SQL 示例"""
    writer = runtime.stream_writer
    step = "召回 SQL 示例"
    writer({"type": "progress", "step": step, "status": "running"})

    try:
        # 只要问题 向量仓储和 Embedding 客户端，不要关键词和 LLM 扩展
        query = state["query"]
        sql_qdrant_repository = runtime.context["sql_qdrant_repository"]
        embedding_client = runtime.context["embedding_client"]

        # 只对完整原始 query 做一次向量检索，保留句式结构与查询意图
        embedding = await embedding_client.aembed_query(query)
        retrieved_sql_examples: list[SQLExample] = await sql_qdrant_repository.search(embedding)

        logger.info(f"检索到 SQL 示例：{[ex.id for ex in retrieved_sql_examples]}")
        writer({"type": "progress", "step": step, "status": "success"})
        return {"retrieved_sql_examples": retrieved_sql_examples}
    except Exception as e:
        logger.error(f"{step} failed: {e}")
        writer({"type": "progress", "step": step, "status": "error"})
        raise