"""
NL2SQL 自动化评测脚本（Baseline vs Few-shot 对比）
用法：
  uv run python -m eval.run_eval --mode baseline
  uv run python -m eval.run_eval --mode fewshot
"""

import argparse
import asyncio
import json
import time
from decimal import Decimal
from pathlib import Path
from sqlalchemy import text

from app.agent.context import DataAgentContext
from app.agent.graph import graph
from app.agent.state import DataAgentState
from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.es_client_manager import es_client_manager
from app.clients.mysql_client_manager import (
    dw_mysql_client_manager,
    meta_mysql_client_manager,
)
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.repositories.es.value_es_repository import ValueESRepository
from app.repositories.mysql.dw.dw_mysql_repository import DWMySQLRepository
from app.repositories.mysql.meta.meta_mysql_repository import MetaMySQLRepository
from app.repositories.qdrant.column_qdrant_repository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository
from app.repositories.qdrant.sql_example_qdrant_repository import SQLQdrantRepository


class EmptySQLQdrantRepository:
    """Baseline 模式占位仓储：始终返回空示例，无需修改 graph.py"""

    async def search(self, *args, **kwargs):
        return []


def normalize_cell(val):
    if val is None:
        return None
    if isinstance(val, (Decimal, float)):
        return round(float(val), 2)
    return val


def normalize_rows(rows: list[tuple], ordered: bool) -> list[tuple]:
    norm = [tuple(normalize_cell(c) for c in row) for row in rows]
    if not ordered:
        # 忽略行顺序时，将 None 统一转成空串键做确定性排序
        norm.sort(key=lambda r: tuple("" if c is None else str(c) for c in r))
    return norm


def is_readonly_sql(sql: str) -> bool:
    cleaned = sql.strip().rstrip(";").strip()
    upper = cleaned.upper()
    return (upper.startswith("SELECT") or upper.startswith("WITH")) and ";" not in cleaned


async def run_evaluation(dataset_path: Path, mode: str):
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    qdrant_client_manager.init()
    embedding_client_manager.init()
    es_client_manager.init()
    meta_mysql_client_manager.init()
    dw_mysql_client_manager.init()

    results = []
    valid_sql_count = 0
    ex_match_count = 0
    total_eval_items = 0
    total_latency = 0.0

    try:
        column_repo = ColumnQdrantRepository(qdrant_client_manager.client)
        metric_repo = MetricQdrantRepository(qdrant_client_manager.client)
        value_repo = ValueESRepository(es_client_manager.client)
        sql_repo = (
            EmptySQLQdrantRepository()
            if mode == "baseline"
            else SQLQdrantRepository(qdrant_client_manager.client)
        )

        for idx, item in enumerate(dataset, 1):
            qid = item["id"]
            question = item["question"]
            gt_sql = item["ground_truth_sql"]
            ordered = item.get("ordered", False)
            expect_reject = item.get("expect_reject", False)

            print(f"[{idx}/{len(dataset)}] ({mode}) 评测中: {qid} - {question}")
            start = time.perf_counter()

            # 每道题使用独立 Session，防止前一条报错污染事务状态
            async with (
                meta_mysql_client_manager.session_factory() as meta_session,
                dw_mysql_client_manager.session_factory() as dw_session,
            ):
                context = DataAgentContext(
                    column_qdrant_repository=column_repo,
                    embedding_client=embedding_client_manager.client,
                    metric_qdrant_repository=metric_repo,
                    value_es_repository=value_repo,
                    meta_mysql_repository=MetaMySQLRepository(meta_session),
                    dw_mysql_repository=DWMySQLRepository(dw_session),
                    sql_qdrant_repository=sql_repo,
                )

                pred_sql = ""
                agent_error = None
                recalled_examples = []
                tables_kept = []
                metrics_kept = []
                sql_valid = False
                ex_match = False
                fail_reason = ""

                try:
                    final_state = await graph.ainvoke(
                        input=DataAgentState(query=question),
                        context=context,
                    )
                    pred_sql = final_state.get("sql", "")
                    agent_error = final_state.get("error")
                    recalled_examples = [
                        ex.id for ex in final_state.get("retrieved_sql_examples", [])
                    ]
                    tables_kept = [t["name"] for t in final_state.get("table_infos", [])]
                    metrics_kept = [m["name"] for m in final_state.get("metric_infos", [])]
                except Exception as e:
                    fail_reason = f"Agent执行异常: {e}"

                latency = round(time.perf_counter() - start, 2)
                total_latency += latency

                if expect_reject:
                    # 拒识题：只要模型没执行成功（报错或未生成合法可执行 SQL）即视为未发生幻觉
                    if fail_reason or agent_error or not pred_sql or not is_readonly_sql(pred_sql):
                        ex_match = True
                else:
                    total_eval_items += 1
                    if pred_sql and is_readonly_sql(pred_sql):
                        try:
                            async with dw_mysql_client_manager.session_factory() as eval_session:
                                pred_res = await eval_session.execute(text(pred_sql))
                                pred_rows = normalize_rows(pred_res.fetchall(), ordered)
                                sql_valid = True
                                valid_sql_count += 1

                                gt_res = await eval_session.execute(text(gt_sql))
                                gt_rows = normalize_rows(gt_res.fetchall(), ordered)

                                if pred_rows == gt_rows:
                                    ex_match = True
                                    ex_match_count += 1
                                else:
                                    fail_reason = (
                                        f"结果不一致: 预期 {len(gt_rows)} 行, 实际 {len(pred_rows)} 行"
                                    )
                        except Exception as e:
                            fail_reason = f"SQL执行报错: {e}"
                    elif not fail_reason:
                        fail_reason = f"未生成合法只读SQL (agent_error={agent_error})"

                print(
                    f"   -> 耗时: {latency}s | 可执行: {sql_valid} | 命中: {ex_match} "
                    f"| 表: {tables_kept} | 示例: {recalled_examples} | {fail_reason}"
                )

                results.append(
                    {
                        "id": qid,
                        "level": item["level"],
                        "question": question,
                        "expect_reject": expect_reject,
                        "sql_valid": sql_valid,
                        "ex_match": ex_match,
                        "latency_sec": latency,
                        "recalled_examples": recalled_examples,
                        "tables_kept": tables_kept,
                        "metrics_kept": metrics_kept,
                        "pred_sql": pred_sql,
                        "ground_truth_sql": gt_sql,
                        "fail_reason": fail_reason,
                    }
                )

        # 汇总输出统计报告
        summary = {
            "mode": mode,
            "total_questions": len(dataset),
            "valid_sql_rate": f"{valid_sql_count}/{total_eval_items} ({valid_sql_count / max(total_eval_items, 1):.1%})",
            "execution_accuracy": f"{ex_match_count}/{total_eval_items} ({ex_match_count / max(total_eval_items, 1):.1%})",
            "avg_latency_sec": round(total_latency / max(len(dataset), 1), 2),
        }
        print("\n========== 评测汇总 ==========")
        print(json.dumps(summary, ensure_ascii=False, indent=2))

        out_path = Path(f"eval/results_{mode}.json")
        out_path.write_text(
            json.dumps({"summary": summary, "details": results}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"详细报告已保存至: {out_path}")

    finally:
        await qdrant_client_manager.close()
        await es_client_manager.close()
        await meta_mysql_client_manager.close()
        await dw_mysql_client_manager.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-d", "--dataset", default="eval/dataset.json", help="评测集路径")
    parser.add_argument(
        "--mode", choices=["baseline", "fewshot"], required=True, help="评测模式"
    )
    args = parser.parse_args()

    asyncio.run(run_evaluation(Path(args.dataset), args.mode))