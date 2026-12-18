# 🛒 Ecom-NL2SQL-Agent：基于混合检索与 Few-shot 增强的电商智能问数助手

> 本项目基于优秀开源项目 [`didilili/shopkeeper-agent`](https://github.com/didilili/shopkeeper-agent) 进行二次演进与功能增强，重点补齐了 **SQL Few-shot 并行召回**、**自适应多模态图表系统** 以及 **45 题分级自动化 NL2SQL 评测体系**。

---

## ✨ 相比原版的新增能力

| 能力维度 | 原版能力 | 本项目新增 |
| :--- | :--- | :--- |
| **检索增强（RAG）** | 字段向量 + 指标向量 + 取值全文三路召回 | 新增**第四路 SQL Few-shot 向量召回**，支持入库前预检、仅自然语言问句向量化与幂等更新 |
| **前端交互与交付** | 仅支持单轮纯数据表格展示 | 新增 **`build_chart` 决策节点**，支持 **KPI 指标卡 / 柱状图 / 折线图 / 饼图** 自适应渲染、图表/表格切换及异常自动降级 |
| **流程图可视化** | 12 个基础 LangGraph 执行节点 | 新增 2 个节点，前端实时流程轨同步扩展 `召回 SQL 示例` `生成图表` 节点状态可视化 |
| **质量评估（Eval）** | 人工单点试跑观察效果 | **45 题分级评测集（L1~L4）与自动化 AB 评测脚本**，支持结果集归一化比对与耗时统计 |

---

## 🖼️ 效果展示

![](docs/images/shopkeeper-agent-query-result.png)
- 节点渲染：新增第四路 SQL Few-shot 向量召回节点和结尾生成图表节点
- 图表版块：结合前置规则与模型判断自动生成图表，支持“图表视图 / 原始表格”按钮切换

---

## 🏗️ 系统架构与 LangGraph 工作流

系统采用 `API -> Service -> Agent -> Repository -> Client` 分层架构，结合 `MySQL`（教学数仓 + 元数据库）、`Qdrant`（字段/指标/SQL示例向量库）、`Elasticsearch`（枚举值全文索引）与 `FastAPI + SSE` 实时流式推送：

```text
[用户提问]
   │
   ▼
[抽取关键词] ──┬──> [召回字段信息 (Qdrant)] ──┐
               ├──> [召回指标信息 (Qdrant)] ──┼──> [合并召回信息] ──────> [过滤表]
               ├──> [召回字段取值 (ES)]     ──┤         │                    │
               └──> [召回 SQL 示例 (Qdrant)]──┘         ▼                    ▼
                                                    [过滤指标] ────>  [添加额外上下文]
                                                                             │
                                                                             ▼
                                                                       [生成 SQL]
                                                                             │
                                                                             ▼
                                                                       [校验 SQL]
                                                                       /        \
                                                               (通过) /          \ (报错)
                                                                     ▼            ▼
                                                                 [执行 SQL] <── [校正 SQL]
                                                                     │
                                                                     ▼
                                                          [生成图表 (build_chart)]
                                                                     │
                                                                     ▼
                                                                [前端渲染交付]
```

---

## 📊 自动化评测结果

为量化评估 SQL Few-shot 召回在不同参数规模端侧模型下的真实收益，借助 Gemini 构建了与示例库严格隔离的 45 道评测题（`eval/dataset.json`）：
- `L1_basic`（10 题）：单表与基础时间聚合
- `L2_join_value`（14 题）：多表关联与口语枚举值映射（如“黄金会员 → 黄金”）
- `L3_complex`（15 题）：横向条件对比、窗口占比、月度环比增长、分组 TopN
- `L4_reject`（6 题）：超纲实体/指标越界防幻觉测试

| 本地模型 | 实验模式 | SQL 可执行率 | 执行准确率 (EX) | L3 复杂查询 EX | 平均端到端耗时 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Qwen3.5-4B** | Baseline（无示例） | `13/39 (33.3%)` | `4/39 (10.3%)` | `0/15 (0.0%)` | `7.75s` |
| **Qwen3.5-4B** | **+ Few-shot 召回** | **`37/39 (94.9%)`** | `20/39 (51.3%)` | `6/15 (40.0%)` | **`6.81s` (-12.1%)** |
| **Qwen3.5-9B** | Baseline（无示例） | `12/39 (30.8%)` | `6/39 (15.4%)` | `1/15 (6.7%)` | `12.76s` |
| **Qwen3.5-9B** | **+ Few-shot 召回** | `35/39 (89.7%)` | **`24/39 (61.5%)`** | **`9/15 (60.0%)`** | `12.01s` (-5.9%) |

- 如果想要了解更多 Qwen 3.5 系列的本地模型测试，可以前往我的博客文章[电商 NL2SQL 智能体的本地模型测试](https://limovane.top/posts/ecom_nl2sql_agent/)了解更多

### 🔍 实验结论与归因
1. **检索增强的收益高于单纯扩大参数量**：`Qwen3.5-4B` 接入 Few-shot 后执行准确率达到 `51.3%`、平均耗时 `6.81s`，明显优于 `Qwen3.5-9B` 无示例裸跑的 `15.4%` 与 `12.76s`，说明在端侧轻量模型上补充结构化示例比单纯增加参数更具性价比。
2. **Few-shot 同步降低了端到端耗时**：引入示例后两款模型的平均耗时均有所下降，其中 `4B` 下降 `12.1%`、`9B` 下降 `5.9%`。示例提前规范了日期字段与 SQL 骨架，减少了语法报错触发 `correct_sql` 二次纠错的链路开销。
3. **参数规模提升主要解锁复杂推理上限**：`Qwen3.5-9B` 结合 Few-shot 后进一步掌握了 `WITH` 与 `ROW_NUMBER()` 分组排序写法，将 `L3` 复杂查询准确率由 `4B` 的 `40.0%` 提升至 `60.0%`，并在部分 `L4` 超纲题中触发了主动拒识。
4. **核心失分归因**：当前错误主要集中在语义与输出粒度偏差，其中在 `SELECT` 或 `GROUP BY` 中多输出筛选维度列与额外对比列的情况占 `9B` 错题半数以上，另有少数复合指标口径与分组粒度理解偏差，以及少量中文全角逗号和 `MySQL` 子查询 `LIMIT` 语法报错。
---

## 🛠️ 技术栈

* **后端与编排**：Python 3.12+、FastAPI、LangGraph、LangChain、SQLAlchemy、Pydantic、uv
* **数据与检索**：MySQL 8.0（数仓 & 元数据）、Qdrant（向量检索）、Elasticsearch（全文检索）、TEI (`BAAI/bge-large-zh-v1.5`)、Jieba
* **前端展示**：React、TypeScript、Vite、Tailwind CSS、ECharts、Lucide React、SSE

---

## 🚀 快速开始

### 1. 克隆仓库与启动基础服务
```bash
git clone https://github.com/LimoVane/ecom-nl2sql-agent.git
cd ecom-nl2sql-agent/docker
docker compose up -d
cd ..
```

### 2. 配置环境与安装依赖

```yaml
llm:
  model_name: Qwen_Qwen3.5-9B-Q5_K_M.gguf
  api_key: ${oc.env:LLM_API_KEY}
  base_url: http://127.0.0.1:8080/v1
```
- 按自己的模型配置修改 `app_config.yaml` 中的内容，或者配置 `.env`

```bash
uv sync
```
- 安装本项目所需依赖

### 3. 构建知识库与 SQL 示例库
```bash
uv run python -m app.scripts.build_meta_knowledge -c conf/meta_config.yaml

uv run python -m app.scripts.build_sql_examples -d data/sql_examples.json --recreate
```
1. 初始化元数据知识库（MySQL / Qdrant / ES）
2. 校验并导入 SQL 示例向量库

### 4. 启动后端与前端
```bash
uv run fastapi dev main.py

cd frontend
pnpm install
pnpm dev
```

---

## 🧪 复现自动化评测

```bash
uv run python -m eval.run_eval --mode baseline

uv run python -m eval.run_eval --mode fewshot
```
详细报告将自动导出至 `eval/results_baseline.json` 与 `eval/results_fewshot.json`。

---

## 🗺️ 架构取舍与优化边界

- **多轮 SQL 自动修正循环**：
  虽然理论上可以通过循环重试 `correct_sql` 进一步修复语法错误，但实测发现受限于 `4B / 9B` 端侧模型本身的纠错推理上限，多次循环不仅对最终执行准确率提升非常有限，还会成倍拉长端到端等待时间。因此当前仅保留**单次校正兜底**，将精力集中在前置 Few-shot 示例召回以提升一次生成命中率。
- **后置 SQL 全角标点清洗**：
  端侧模型在生成中文别名后偶发带出全角逗号 `，`，在 `4B` 与 `9B` 实验中均有出现。但经实测对比，加入后置标点清洗后对最终 EX 准确率改善有限——出现格式错乱的查询往往同时伴随字段或指标口径错误，单纯修通语法仍无法得到正确业务结果。因此未在核心节点堆砌正则补丁，而是优先通过 Few-shot 范例锚定输出格式规范。
- **多轮对话记忆与追问改写**：
  本项目现阶段定位为**高确定性的单轮取数与自动可视化工具**，而非开放域对话系统。在当前轻量级模型底座上引入多轮历史上下文与查询改写，容易带来额外的推理延迟及历史上下文干扰，故当前版本暂不纳入多轮状态管理，优先保障单轮问数与图表交付的闭环体验。
---

## 🙏 致谢

本项目底层问数骨架与教学数仓设计源自开源项目 [`didilili/shopkeeper-agent`](https://github.com/didilili/shopkeeper-agent)，在此向原作者表示感谢。

如果发现本项目有什么问题，欢迎指正。我衷心感谢所有为开源项目做出贡献的开发者。