/**
 * 智能体类型定义
 * 定义问数智能体前端使用的 SSE 事件、流程步骤和聊天消息类型
 */
export type ProgressStatus = "running" | "success" | "error";

export type ProgressEvent = {
  type: "progress";
  step: string;
  status: ProgressStatus;
};

export type ResultEvent = {
  type: "result";
  data: unknown;
};

export type ChartCardItem = {
  label: string;
  value: string | number | null;
};

export type ChartData = {
  chart_type: "kpi" | "bar" | "line" | "pie";
  title: string;
  cards?: ChartCardItem[];
  option?: Record<string, unknown>;
};

export type ChartEvent = {
  type: "chart";
  data: ChartData;
};

export type ErrorEvent = {
  type: "error";
  message: string;
};

export type AgentEvent = ProgressEvent | ResultEvent | ChartEvent | ErrorEvent;

export type StepState = {
  step: string;
  status: ProgressStatus;
  updatedAt: number;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: number;
  status?: "streaming" | "done" | "error";
  steps?: StepState[];
  result?: unknown;
  chart?: ChartData;
  error?: string;
};