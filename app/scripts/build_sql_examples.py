"""
SQL 示例库构建脚本入口
流程：读取 JSON -> 数仓 EXPLAIN 预检 -> 批量向量化 question -> 幂等写入 Qdrant
"""

import argparse
import asyncio
import json
from pathlib import Path

from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.mysql_client_manager import dw_mysql_client_manager
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.entities.sql_example import SQLExample
from app.repositories.mysql.dw.dw_mysql_repository import DWMySQLRepository
from app.repositories.qdrant.sql_example_qdrant_repository import SQLQdrantRepository


def is_safe_readonly_sql(sql: str) -> bool:
    cleaned = sql.strip().rstrip(";").strip()
    upper = cleaned.upper()
    return (upper.startswith("SELECT") or upper.startswith("WITH")) and ";" not in cleaned


async def build(data_path: Path, recreate: bool, skip_validate: bool):
    examples = [SQLExample(**item) for item in json.loads(data_path.read_text(encoding="utf-8"))]
    examples = [ex for ex in examples if ex.verified]
    if not examples:
        print("没有可入库的已审核示例。")
        return

    dw_mysql_client_manager.init()
    qdrant_client_manager.init()
    embedding_client_manager.init()

    try:
        # 1. 可选：利用数仓 EXPLAIN 预检 SQL 语法与表字段合法性
        if not skip_validate:
            async with dw_mysql_client_manager.session_factory() as dw_session:
                dw_repo = DWMySQLRepository(dw_session)
                for ex in examples:
                    if not is_safe_readonly_sql(ex.sql):
                        raise ValueError(f"示例 [{ex.id}] 非只读单条查询 SQL，拒绝入库: {ex.sql}")
                    await dw_repo.validate(ex.sql)
            print(f"SQL 预检通过：共 {len(examples)} 条")

        # 2. 只对自然语言 question 做向量化（SQL 作为 payload 原样保存）
        questions = [ex.question for ex in examples]
        embeddings = await embedding_client_manager.client.aembed_documents(questions)

        # 3. 写入 Qdrant
        qdrant_repo = SQLQdrantRepository(qdrant_client_manager.client)
        await qdrant_repo.ensure_collection(vector_size=len(embeddings[0]), recreate=recreate)
        await qdrant_repo.upsert(examples, embeddings)
        print(f"写入 Qdrant 成功：共 {len(examples)} 条")
    finally:
        await dw_mysql_client_manager.close()
        await qdrant_client_manager.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-d", "--data", required=True, help="SQL 示例 JSON 文件路径")
    parser.add_argument("--recreate", action="store_true", help="是否清空并重建 Qdrant 集合")
    parser.add_argument("--skip-validate", action="store_true", help="是否跳过数仓 EXPLAIN 校验")
    args = parser.parse_args()

    asyncio.run(build(Path(args.data), args.recreate, args.skip_validate))