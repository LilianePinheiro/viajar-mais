"use client";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { day, longDay } from "@/lib/format";

export default function PriceChart({ points, median, format, name, tone = "var(--cash)" }: { points: { day: string; value: number }[]; median?: number; format: (v: number) => string; name: string; tone?: string }) {
  return <div className="chart" role="img" aria-label={`${name}: ${points.length} dias, de ${format(points[0].value)} a ${format(points.at(-1)!.value)}`}>
    <ResponsiveContainer width="100%" height={300}><LineChart data={points} margin={{ top: 16, right: 16, bottom: 4, left: 8 }}>
      <CartesianGrid vertical={false} stroke="var(--rule)" />
      <XAxis dataKey="day" tickFormatter={(d) => day(d)} minTickGap={36} tick={{ fill: "var(--soft)", fontSize: 13 }} stroke="var(--rule)" tickLine={false} />
      <YAxis width={84} tickFormatter={format} domain={["auto", "auto"]} tick={{ fill: "var(--soft)", fontSize: 13 }} axisLine={false} tickLine={false} />
      <Tooltip cursor={{ stroke: "var(--soft)" }} content={({ active, payload }) => active && payload?.length ? <div className="tip"><strong>{format(payload[0].value as number)}</strong><span>{longDay(payload[0].payload.day)}</span></div> : null} />
      {median != null && <ReferenceLine y={median} stroke="var(--soft)" strokeWidth={1.5} strokeDasharray="6 4" />}
      <Line type="linear" dataKey="value" name={name} stroke={tone} strokeWidth={2} dot={points.length < 40 ? { r: 4, fill: tone, stroke: "var(--bg)", strokeWidth: 2 } : false} activeDot={{ r: 6 }} isAnimationActive={false} />
    </LineChart></ResponsiveContainer></div>;
}
