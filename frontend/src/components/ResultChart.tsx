import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import type { ChartData } from "../types/agent";

function formatCardValue(val: string | number | null) {
    if (val === null || val === undefined) return "-";
    if (typeof val === "number") {
        return Number.isInteger(val)
            ? val.toLocaleString("zh-CN")
            : Number(val.toFixed(2)).toLocaleString("zh-CN");
    }
    return String(val);
}

export function ResultChart({ chart }: { chart: ChartData }) {
    const containerRef = useRef<HTMLDivElement | null>(null);

    useEffect(() => {
        if (!containerRef.current || chart.chart_type === "kpi" || !chart.option) {
            return;
        }

        const instance = echarts.init(containerRef.current);
        instance.setOption(chart.option, true);

        const observer = new ResizeObserver(() => {
            instance.resize();
        });
        observer.observe(containerRef.current);

        return () => {
            observer.disconnect();
            instance.dispose();
        };
    }, [chart]);

    if (chart.chart_type === "kpi" && chart.cards?.length) {
        return (
            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {chart.cards.map((card) => (
                    <div
                        key={card.label}
                        className="border border-ink/10 bg-[#fffdf8] px-4 py-3"
                    >
                        <div className="text-xs text-ink/55">{card.label}</div>
                        <div className="mt-1 text-2xl font-semibold tracking-tight text-ink">
                            {formatCardValue(card.value)}
                        </div>
                    </div>
                ))}
            </div>
        );
    }

    return (
        <div className="mt-4 border border-ink/10 bg-[#fffdf8] p-3">
            <div ref={containerRef} className="h-[320px] w-full" />
        </div>
    );
}