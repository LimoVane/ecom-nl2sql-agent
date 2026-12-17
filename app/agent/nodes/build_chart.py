"""
生成图表节点
"""
import json
from decimal import Decimal

from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.state import DataAgentState
from app.agent.llm import llm
from app.core.log import logger
from app.prompt.prompt_loader import load_prompt


def _to_native(val):
    if isinstance(val, Decimal):
        return float(val)
    return val

def _infer_column_types(rows: list[dict]) -> dict[str, str]:
    sample = rows[0]
    types = {}
    for col, val in sample.items():
        if isinstance(val, (int, float, Decimal)):
            types[col] = "number"
        else:
            types[col] = "string"
    return types


def _build_echarts_option(spec: dict, rows: list[dict]) -> dict | None:
    chart_type = spec.get("chart_type", "table")
    title = spec.get("title") or "数据查询结果"
    x_field = spec.get("x_field")
    y_fields = spec.get("y_fields") or []

    if not rows:
        return None

    available_cols = set(rows[0].keys())

    # KPI 指标卡
    if chart_type == "kpi" and len(rows) == 1:
        cards = [
            {"label": str(k), "value": _to_native(v)}
            for k, v in rows[0].items()
        ]
        return {"chart_type": "kpi", "title": title, "cards": cards}

    # 校验 LLM 的输出
    if chart_type not in {"bar", "line", "pie"}:
        return None
    if not x_field or x_field not in available_cols:
        return None
    valid_y = [f for f in y_fields if f in available_cols]
    if not valid_y:
        return None

    if chart_type == "pie":
        y_col = valid_y[0]
        pie_data = [
            {"name": str(r[x_field]), "value": _to_native(r[y_col])}
            for r in rows
        ]
        return {
            "chart_type": "pie",
            "title": title,
            "option": {
                "title": {"text": title, "left": "center"},
                "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
                "legend": {"bottom": 0},
                "series": [
                    {
                        "name": y_col,
                        "type": "pie",
                        "radius": ["40%", "68%"],
                        "data": pie_data,
                    }
                ],
            },
        }

    # 柱状图 / 折线图
    x_data = [str(r[x_field]) for r in rows]
    series = [
        {
            "name": y_col,
            "type": chart_type,
            "smooth": chart_type == "line",
            "data": [_to_native(r[y_col]) for r in rows],
        }
        for y_col in valid_y
    ]
    return {
        "chart_type": chart_type,
        "title": title,
        "option": {
            "title": {"text": title, "left": "center"},
            "tooltip": {"trigger": "axis"},
            "legend": {"bottom": 0},
            "grid": {"left": "4%", "right": "4%", "bottom": "14%", "containLabel": True},
            "xAxis": {"type": "category", "data": x_data},
            "yAxis": {"type": "value"},
            "series": series,
        },
    }


async def build_chart(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    """基于 SQL 执行结果自动生成图表配置"""
    writer = runtime.stream_writer
    step = "生成图表"
    writer({"type": "progress", "step": step, "status": "running"})

    try:
        rows: list[dict] = state.get("sql_result") or []
        query = state["query"]

        # 结果为空，返回 None
        if not rows:
            logger.info("SQL 结果为空，跳过图表生成")
            writer({"type": "progress", "step": step, "status": "success"})
            return {"chart_data": None}

        col_types = _infer_column_types(rows)
        numeric_cols = [c for c, t in col_types.items() if t == "number"]

        # 无数值列/列数过多/行数过多，返回 None
        if not numeric_cols or len(col_types) > 5 or len(rows) > 30:
            writer({"type": "progress", "step": step, "status": "success"})
            return {"chart_data": None}
        
        # 调用 LLM 判断
        prompt = PromptTemplate(
            template=load_prompt("build_chart"),
            input_variables=["query", "columns_info", "row_count", "sample_rows"],
        )
        chain = prompt | llm | JsonOutputParser()
        spec = await chain.ainvoke(
            {
                "query": query,
                "columns_info": json.dumps(col_types, ensure_ascii=False),
                "row_count": len(rows),
                "sample_rows": json.dumps(
                    rows[:3], ensure_ascii=False, default=_to_native
                ),
            }
        )

        chart_data = _build_echarts_option(spec, rows)
        if chart_data:
            writer({"type": "chart", "data": chart_data})
            logger.info(f"生成图表配置成功: type={chart_data['chart_type']}")
        else:
            logger.info("图表规则校验不适用，降级为纯表格展示")

        writer({"type": "progress", "step": step, "status": "success"})
        return {"chart_data": chart_data}
    except Exception as e:
        logger.warning(f"{step} 降级为表格: {e}")
        writer({"type": "progress", "step": step, "status": "success"})
        return {"chart_data": None}
