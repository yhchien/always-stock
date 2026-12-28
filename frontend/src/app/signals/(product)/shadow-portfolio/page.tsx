"use client"

import { useCallback, useEffect, useState } from "react"

import {
  fetchShadowHistoryPeriods,
  fetchShadowPendingActions,
  fetchShadowPortfolio,
  SHADOW_STRATEGY_VERSIONS,
  type ShadowCompletedTrade,
  type ShadowHistoryDay,
  type ShadowHistoryResponse,
  type ShadowOrderAction,
  type ShadowPendingAction,
  type ShadowPortfolio,
  type ShadowStrategyVersion,
} from "@/lib/api"

const STRATEGY_VERSION_STORAGE_KEY = "always-stock:shadow-portfolio:strategy-version"

const STRATEGY_META: Record<
  ShadowStrategyVersion,
  { label: string; badge: string; description: string; guardLabel: string }
> = {
  v1_frozen: {
    label: "v1（Dual-Engine／雙引擎）",
    badge: "ACTIVE（已修正）",
    description:
      "2026-09-07 起的新週期：用 Continuation、Pullback 等標籤分類股票，" +
      "最多同時持有 6 檔，每檔固定以 100,000 元獨立計算損益；新增獲利保護停利與轉弱換股。",
    guardLabel: "已啟用高檔突破追價保護：接近漲停且收盤貼近最高的突破，不安排隔日追價進場。-12% 硬停損仍保留。",
  },
  V1_MARKET_OVERLAY_202611: {
    label: "202611（市場風險分層）",
    badge: "ACTIVE（已修正）",
    description:
      "在 Dual-Engine 外加大盤風險分層：正常盤照常選股，警戒／防守盤收緊，" +
      "Risk-off 只保留高品質抗跌突破，並保留過去三個循環的歷史回放。",
    guardLabel: "已啟用高檔突破追價保護：接近漲停且收盤貼近最高的突破，不安排隔日追價進場。-12% 硬停損仍保留。",
  },
}

function formatMoney(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—"
  return value.toLocaleString("zh-TW", { maximumFractionDigits: 0 })
}

function formatPct(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—"
  return `${value >= 0 ? "+" : ""}${value.toFixed(2)}%`
}

// 台股慣例：紅漲綠跌（跟美股相反）
function returnTone(value: number | null | undefined): string {
  if (value === null || value === undefined) return "text-slate-400"
  if (value > 0) return "text-red-400"
  if (value < 0) return "text-green-400"
  return "text-slate-300"
}

const ACTION_META: Record<ShadowOrderAction, { emoji: string; label: string; tone: string }> = {
  BUY: { emoji: "🟢", label: "BUY（買進）", tone: "border-emerald-500/50 bg-emerald-500/10" },
  ADD: { emoji: "🔵", label: "ADD（加碼）", tone: "border-sky-500/50 bg-sky-500/10" },
  SELL: { emoji: "🔴", label: "SELL（賣出）", tone: "border-rose-500/50 bg-rose-500/10" },
}

const EXIT_REASON_LABELS: Record<string, string> = {
  P4_STOP: "P4_STOP（P4 停止觀察）",
  OFFICIAL_EXIT: "OFFICIAL_EXIT（魚尾週期結束）",
  TAKE_PROFIT: "TAKE_PROFIT（固定停利 +10%）",
  REAL_POSITION_STOP_LOSS: "REAL_POSITION_STOP_LOSS（實際持倉停損 -8%）",
  FORWARD_HIGH_MOMENTUM_ROTATION: "FORWARD_HIGH_MOMENTUM_ROTATION（前向測試高動能換股）",
  CYCLE_RESET: "CYCLE_RESET（循環期滿強制平倉）",
  // v1_frozen Dual-Engine（2026-09-07 起）專屬出場原因
  CONTINUATION_STARTER_FAST_FAIL: "CONTINUATION_STARTER_FAST_FAIL（延續 Starter 快速停損 -5%）",
  CONTINUATION_NOT_CONFIRMED: "CONTINUATION_NOT_CONFIRMED（未證明延續）",
  CONTINUATION_CONFIRMED_STOP: "CONTINUATION_CONFIRMED_STOP（確認後停損 -8%）",
  CONTINUATION_TRAILING_EXIT: "CONTINUATION_TRAILING_EXIT（從高點回吐出場）",
  CONTINUATION_ROTATION: "CONTINUATION_ROTATION（延續引擎輪動換股）",
  EXTENDED_BREAKOUT_GAP_RISK: "EXTENDED_BREAKOUT_GAP_RISK（高檔突破追價風險，不安排隔日進場）",
  PROFIT_PROTECTION_EXIT: "PROFIT_PROTECTION_EXIT（獲利保護停利）",
  PROFIT_PROTECTION_ROTATION: "PROFIT_PROTECTION_ROTATION（獲利轉弱換股）",
  PULLBACK_REAL_STOP: "PULLBACK_REAL_STOP（拉回部位實際停損 -8%）",
  PULLBACK_RECOVERY_FAILED: "PULLBACK_RECOVERY_FAILED（拉回回穩失敗）",
  PERIOD_END_SETTLEMENT: "PERIOD_END_SETTLEMENT（回測期末結算）",
}

const ENTRY_PATTERN_LABELS: Record<string, string> = {
  CONTINUATION_STARTER: "CONTINUATION_STARTER（延續 Starter 首次進場）",
  CONTINUATION_EARLY_HIGH_MOMENTUM: "CONTINUATION_EARLY_HIGH_MOMENTUM（早期高動能）",
  CONTINUATION_EARLY_REACCEL: "CONTINUATION_EARLY_REACCEL（早期重新加速）",
  CONTINUATION_BREAKOUT_SURGE: "CONTINUATION_BREAKOUT_SURGE（突破爆發）",
  CONTINUATION_BREAKOUT_CONFIRMED: "CONTINUATION_BREAKOUT_CONFIRMED（突破確認）",
  CONTINUATION_SUSTAINED_BREAKOUT: "CONTINUATION_SUSTAINED_BREAKOUT（持續突破）",
  CONTINUATION_PULLBACK_RIDE: "CONTINUATION_PULLBACK_RIDE（強勢整理續抱）",
  PULLBACK_RECOVERY_ENTRY: "PULLBACK_RECOVERY_ENTRY（拉回回穩進場）",
}

function formatEntryPattern(value: string | null | undefined): string {
  if (!value) return "—"
  return ENTRY_PATTERN_LABELS[value] ?? value
}

function formatActionReason(value: string | null | undefined): string {
  if (!value) return "—"
  return EXIT_REASON_LABELS[value] ?? ENTRY_PATTERN_LABELS[value] ?? value
}

function StatBox({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
      <p className="text-[11px] text-slate-500">{label}</p>
      <p className={`mt-1 text-lg font-semibold ${tone ?? "text-slate-100"}`}>{value}</p>
    </div>
  )
}

function StrategyConfigCard({
  title,
  config,
  hash,
}: {
  title: string
  config: Record<string, unknown> | null
  hash: string | null
}) {
  return (
    <div className="rounded-lg border border-indigo-900/50 bg-indigo-950/20 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold text-indigo-200">{title}</p>
        {hash && <span className="font-mono text-[10px] text-indigo-300/70">config {hash.slice(0, 12)}</span>}
      </div>
      <details className="mt-2">
        <summary className="cursor-pointer text-xs text-slate-400 hover:text-slate-200">
          查看完整參數組合
        </summary>
        <pre className="mt-2 max-h-96 overflow-auto rounded border border-slate-800 bg-slate-950/70 p-3 text-[10px] leading-4 text-slate-300">
          {JSON.stringify(config ?? {}, null, 2)}
        </pre>
      </details>
    </div>
  )
}

function ActionCard({ action }: { action: ShadowPendingAction }) {
  const meta = ACTION_META[action.action]
  return (
    <article className={`rounded-lg border p-3 ${meta.tone}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold text-slate-100">
          {meta.emoji} {meta.label} <span className="font-mono">{action.stock_id}</span> {action.stock_name}
        </span>
        <span className="shrink-0 text-[11px] text-slate-400">
          {action.units} 單位{action.planned_amount ? `・約 ${formatMoney(action.planned_amount)} 元` : ""}
        </span>
      </div>
      {action.entry_pattern && (
        <p className="mt-1 text-xs text-slate-400">進場型態：{formatEntryPattern(action.entry_pattern)}</p>
      )}
      {action.reason && <p className="mt-1 text-xs leading-5 text-slate-400">原因：{formatActionReason(action.reason)}</p>}
      <p className="mt-2 text-[11px] text-slate-500">
        訊號日 {action.signal_date} → 下一個交易日執行
      </p>
    </article>
  )
}

function TradeCard({ trade }: { trade: ShadowCompletedTrade }) {
  return (
    <article className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold text-slate-100">
          <span className="font-mono">{trade.stock_id}</span> {trade.stock_name}
        </span>
        <span className={`text-sm font-semibold ${returnTone(trade.realized_return_pct)}`}>
          {formatPct(trade.realized_return_pct)}
        </span>
      </div>
      <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-slate-400">
        <span>買進 {trade.entry_execution_date} @ {trade.entry_price.toFixed(2)}</span>
        <span>賣出 {trade.exit_execution_date} @ {trade.exit_price.toFixed(2)}</span>
        <span>持有 {trade.holding_days} 天</span>
        <span>損益 {formatMoney(trade.realized_pnl)} 元</span>
      </div>
      <p className="mt-2 text-[11px] text-slate-500">
        進場型態 {formatEntryPattern(trade.entry_type)}・進場時動能 {trade.entry_momentum?.toFixed(1) ?? "—"}・
        進場時報酬 {formatPct(trade.entry_mark_to_market_return)}
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <span className="rounded border border-slate-700 bg-slate-800/60 px-1.5 py-0.5 text-[10px] text-slate-300">
          出場原因：{EXIT_REASON_LABELS[trade.exit_reason] ?? trade.exit_reason}
        </span>
        {trade.followed_by_rotation && (
          <span className="rounded border border-amber-500/50 bg-amber-500/10 px-1.5 py-0.5 text-[10px] text-amber-200">
            🔄 賣出後同天換股
          </span>
        )}
        <span className="rounded border border-slate-700 bg-slate-800/60 px-1.5 py-0.5 text-[10px] text-slate-400">
          第 {trade.cycle_number} 循環
        </span>
      </div>
    </article>
  )
}

function HistoryDayRow({
  day,
  expanded,
  onToggle,
}: {
  day: ShadowHistoryDay
  expanded: boolean
  onToggle: () => void
}) {
  return (
    <div className="border-b border-slate-800/80 last:border-b-0">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className="grid w-full grid-cols-[auto_1fr_auto_auto_auto_auto] items-center gap-2 px-3 py-2.5 text-left text-xs hover:bg-slate-800/40 sm:gap-4"
      >
        <span aria-hidden className="text-slate-500">{expanded ? "▾" : "▸"}</span>
        <span className="font-mono text-slate-200">{day.trade_date}</span>
        <span className={returnTone(day.daily_return_pct)}>{formatPct(day.daily_return_pct)}</span>
        <span className={returnTone(day.total_return_pct)}>{formatPct(day.total_return_pct)}</span>
        <span className="text-slate-400">{formatMoney(day.total_equity)}</span>
        <span className="text-right text-slate-500">{day.executed_orders.length} 筆動作</span>
      </button>

      {expanded && (
        <div className="grid gap-3 border-t border-slate-800 bg-slate-950/40 px-4 py-3 sm:grid-cols-2">
          {day.settlement_reset && (
            <p className="sm:col-span-2 rounded border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
              期末結算：已按期末可用最低價全部賣出；結算後下一循環本金重設為 {formatMoney(day.settlement_cash)} 元。
            </p>
          )}
          <div>
            <p className="mb-2 text-[11px] font-semibold text-slate-300">當日成交動作</p>
            {day.executed_orders.length === 0 ? (
              <p className="text-xs text-slate-500">當日沒有成交。</p>
            ) : (
              <div className="space-y-2">
                {day.executed_orders.map((order) => {
                  const meta = ACTION_META[order.action]
                  return (
                    <div key={order.id} className={`rounded border p-2 ${meta.tone}`}>
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <span className="font-semibold text-slate-100">
                          {meta.emoji} {meta.label} <span className="font-mono">{order.stock_id}</span> {order.stock_name}
                        </span>
                        <span className="text-slate-300">
                          {order.execution_price !== null ? `@ ${order.execution_price.toFixed(2)}` : "—"}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-500">
                        {formatActionReason(order.reason ?? order.entry_pattern)}・{order.units} 單位
                      </p>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
          <div>
            <p className="mb-2 text-[11px] font-semibold text-slate-300">當日完成交易</p>
            {day.completed_trades.length === 0 ? (
              <p className="text-xs text-slate-500">當日沒有平倉交易。</p>
            ) : (
              <div className="space-y-2">
                {day.completed_trades.map((trade) => <TradeCard key={trade.id} trade={trade} />)}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function HistoryPeriodRow({
  period,
  expanded,
  onToggle,
  expandedDay,
  onToggleDay,
}: {
  period: ShadowHistoryResponse
  expanded: boolean
  onToggle: () => void
  expandedDay: string | null
  onToggleDay: (tradeDate: string) => void
}) {
  const executedActionCount = period.trading_days.reduce(
    (sum, day) => sum + day.executed_orders.length,
    0,
  )
  const strategyDayCount = period.trading_days.filter((day) => !day.settlement_reset).length
  const emptySettlement = period.completed_trade_count === 0
  return (
    <div className="border-b border-slate-800/80 last:border-b-0">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className="grid w-full grid-cols-[auto_1fr_auto_auto_auto_auto] items-center gap-2 px-3 py-3 text-left text-xs hover:bg-slate-800/40 sm:gap-4"
      >
        <span aria-hidden className="text-slate-500">{expanded ? "▾" : "▸"}</span>
        <span className="font-mono text-slate-200">
          {period.start_date ?? "—"} ～ {period.end_date ?? "—"}
        </span>
        <span className={emptySettlement ? "text-amber-300" : "text-slate-400"}>
          {emptySettlement ? "無成交・現金結算" : `${strategyDayCount} 日 + 結算`}
        </span>
        <span className={returnTone(period.period_return_pct)}>{formatPct(period.period_return_pct)}</span>
        <span className="text-slate-400">
          勝率 {period.win_rate_pct === null ? "—" : `${period.win_rate_pct.toFixed(1)}%`}
        </span>
        <span className="text-right text-slate-500">{executedActionCount} 筆動作</span>
      </button>

      {expanded && (
        <div className="border-t border-slate-800 bg-slate-950/40 p-3">
          <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-6">
            <StatBox label="期間起始權益" value={formatMoney(period.start_equity)} />
            <StatBox label="期間結束權益" value={formatMoney(period.end_equity)} />
            <StatBox label="期間報酬" value={formatPct(period.period_return_pct)} tone={returnTone(period.period_return_pct)} />
            <StatBox label="週期累計損益" value={formatMoney(period.cycle_realized_pnl)} tone={returnTone(period.cycle_realized_pnl)} />
            <StatBox
              label="勝率（已平倉）"
              value={period.win_rate_pct === null ? "—" : `${period.win_rate_pct.toFixed(2)}%`}
              tone={period.win_rate_pct !== null && period.win_rate_pct >= 50 ? "text-red-300" : "text-slate-100"}
            />
            <StatBox label="成交動作" value={`${executedActionCount} 筆`} />
          </div>
          <StrategyConfigCard
            title={`第 ${period.cycle_number ?? "—"} 循環使用的參數組合`}
            config={period.strategy_config}
            hash={period.strategy_config_hash}
          />
          <p className="mb-3 text-[11px] text-amber-300/80">
            {emptySettlement
              ? `${strategyDayCount} 個策略交易日內沒有持倉，${period.end_date} 完成現金結算；下一循環本金重設為 ${formatMoney(period.settlement_cash)} 元。`
              : `${strategyDayCount} 個策略交易日後，${period.end_date} 完成期末結算；下一循環本金重設為 ${formatMoney(period.settlement_cash)} 元。`}
            期間報酬依實際結算成交價計算。
          </p>
          <div className="overflow-hidden rounded-lg border border-slate-800">
            <div className="grid grid-cols-[auto_1fr_auto_auto_auto_auto] gap-2 bg-slate-900 px-3 py-2 text-[10px] text-slate-500 sm:gap-4">
              <span />
              <span>交易日</span>
              <span>日報酬</span>
              <span>累積</span>
              <span>總權益</span>
              <span className="text-right">動作</span>
            </div>
            {period.trading_days.map((day) => (
              <HistoryDayRow
                key={day.trade_date}
                day={day}
                expanded={expandedDay === day.trade_date}
                onToggle={() => onToggleDay(day.trade_date)}
              />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

export default function ShadowPortfolioPage() {
  const [strategyVersion, setStrategyVersion] = useState<ShadowStrategyVersion>("V1_MARKET_OVERLAY_202611")

  // 讀 localStorage 記住上次選擇
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STRATEGY_VERSION_STORAGE_KEY)
      if (saved && (SHADOW_STRATEGY_VERSIONS as readonly string[]).includes(saved)) {
        setStrategyVersion(saved as ShadowStrategyVersion)
      }
    } catch {
      // ignore
    }
  }, [])

  const selectStrategyVersion = useCallback((next: ShadowStrategyVersion) => {
    setStrategyVersion(next)
    try {
      window.localStorage.setItem(STRATEGY_VERSION_STORAGE_KEY, next)
    } catch {
      // ignore
    }
  }, [])

  const [portfolio, setPortfolio] = useState<ShadowPortfolio | null>(null)
  const [actions, setActions] = useState<ShadowPendingAction[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [historyPeriods, setHistoryPeriods] = useState<Awaited<ReturnType<typeof fetchShadowHistoryPeriods>> | null>(null)
  const [historyLoading, setHistoryLoading] = useState(true)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [historyCollapsed, setHistoryCollapsed] = useState(false)
  const [expandedHistoryPeriod, setExpandedHistoryPeriod] = useState<string | null>(null)
  const [expandedHistoryDay, setExpandedHistoryDay] = useState<string | null>(null)
  const [strategyHelpCollapsed, setStrategyHelpCollapsed] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    Promise.all([
      fetchShadowPortfolio({ strategyVersion }, { signal: controller.signal }),
      fetchShadowPendingActions({ strategyVersion }, { signal: controller.signal }),
    ])
      .then(([p, a]) => {
        setPortfolio(p)
        setActions(a.actions)
        setError(null)
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted)
          setError(reason instanceof Error ? reason.message : "模擬交易資料載入失敗")
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [strategyVersion])

  useEffect(() => {
    const controller = new AbortController()
    async function run() {
      setHistoryLoading(true)
      setHistoryError(null)
      try {
        const res = await fetchShadowHistoryPeriods(
          { strategyVersion },
          { signal: controller.signal },
        )
        setHistoryPeriods(res)
        setExpandedHistoryPeriod(null)
        setExpandedHistoryDay(null)
      } catch (reason: unknown) {
        if (!controller.signal.aborted) {
          setHistoryError(reason instanceof Error ? reason.message : "歷史回放資料載入失敗")
        }
      } finally {
        if (!controller.signal.aborted) setHistoryLoading(false)
      }
    }
    void run()
    return () => controller.abort()
  }, [strategyVersion])

  const latestHistoricalPeriod = historyPeriods?.periods[historyPeriods.periods.length - 1] ?? null

  return (
    <main className="mx-auto min-h-screen max-w-5xl px-4 py-6 text-slate-100">
      <header className="mb-5">
        <h1 className="text-2xl font-semibold">魚尾模擬交易</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">
          用固定虛擬資金（Paper Trading）模擬策略：不是真的下單，純粹追蹤「如果照這套規則交易，
          現在會是什麼結果」。
        </p>
        <a
          href="/shadow_rotation_flowchart.html"
          target="_blank"
          rel="noreferrer"
          className="mt-3 inline-flex items-center rounded-lg border border-sky-800 bg-sky-950/30 px-3 py-2 text-xs font-medium text-sky-200 transition hover:border-sky-600 hover:bg-sky-900/40"
        >
          查看滿 6 檔換股流程圖 ↗
        </a>

        <div className="mt-4 flex flex-wrap gap-2">
          {SHADOW_STRATEGY_VERSIONS.map((v) => (
            <button
              key={v}
              type="button"
              onClick={() => selectStrategyVersion(v)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                strategyVersion === v
                  ? "border-sky-500/60 bg-sky-500/15 text-sky-100"
                  : "border-slate-700 text-slate-400 hover:border-slate-500 hover:text-slate-200"
              }`}
            >
              <span
                className={`mr-1.5 rounded px-1.5 py-0.5 text-[9px] font-semibold ${
                  v === "V1_MARKET_OVERLAY_202611"
                    ? "bg-emerald-500/20 text-emerald-200"
                    : "bg-slate-700/60 text-slate-300"
                }`}
              >
                {STRATEGY_META[v].badge}
              </span>
              {STRATEGY_META[v].label}
            </button>
          ))}
        </div>
        <p className="mt-2 max-w-3xl text-xs leading-5 text-slate-500">{STRATEGY_META[strategyVersion].description}</p>
        <p className="mt-2 inline-flex rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-1.5 text-xs text-amber-200">
          {STRATEGY_META[strategyVersion].guardLabel}
        </p>

        <section className="mt-4 rounded-lg border border-slate-800 bg-slate-900/40">
          <button
            type="button"
            onClick={() => setStrategyHelpCollapsed((collapsed) => !collapsed)}
            aria-expanded={!strategyHelpCollapsed}
            className="flex w-full items-center justify-between gap-3 p-3 text-left"
          >
            <span className="flex items-center gap-2 text-sm font-semibold text-slate-200">
              <span aria-hidden className="text-slate-400">{strategyHelpCollapsed ? "▸" : "▾"}</span>
              兩個交易策略怎麼運作？
            </span>
            <span className="text-xs text-slate-500">{strategyHelpCollapsed ? "展開說明" : "收合說明"}</span>
          </button>

          {!strategyHelpCollapsed && (
            <div className="grid gap-3 border-t border-slate-800 p-3 text-xs leading-5 text-slate-400 lg:grid-cols-2">
              <div className="rounded-lg border border-sky-900/50 bg-sky-950/20 p-3 lg:col-span-2">
                <p className="font-semibold text-sky-200">v1（Dual-Engine，2026-09-07 起）</p>
                <p className="mt-2 font-medium text-slate-300">核心概念與股票分類</p>
                <p className="mt-1">Continuation、Pullback 與各種 profile 是股票類型標籤，不是不同的資金桶。符合進場條件就建立一筆固定 100,000 元的獨立交易。</p>
                <ul className="mt-1 list-disc space-y-1 pl-4">
                  <li><span className="text-slate-300">同時持股上限：</span>6 檔；只有 6 檔都占用時，才可能啟動符合條件的輪動換股。</li>
                  <li><span className="text-slate-300">固定單位：</span>每檔一次買進 100,000 元，不因中間現金餘額不足而跳過。</li>
                  <li><span className="text-slate-300">週期結算：</span>每 5 個交易週，於下一週第一個開盤日用當日最低價行政結算；例如第一循環 8/1～9/4，9/7 結算並開始下一循環。</li>
                </ul>

                <p className="mt-3 font-medium text-slate-300">Continuation 的七項證據</p>
                <ul className="mt-1 list-disc space-y-1 pl-4">
                  <li><span className="text-slate-300">Role（角色）：</span>是否為 LEADER（領導股）。</li>
                  <li><span className="text-slate-300">Freshness（動能新鮮度）：</span>動能是否剛出現或仍在延續。</li>
                  <li><span className="text-slate-300">Watch quality（魚尾品質）：</span>追蹤品質是否為 READY（可進一步評估）。</li>
                  <li><span className="text-slate-300">Relative strength（相對強度）：</span>相對大盤是否強勢。</li>
                  <li><span className="text-slate-300">Institutional flow（法人流向）：</span>法人是否參與且流向改善。</li>
                  <li><span className="text-slate-300">Price structure（價格結構）：</span>是否接近高點且結構沒有破壞。</li>
                  <li><span className="text-slate-300">Momentum（動能）：</span>綜合動能分數是否達標。</li>
                </ul>
                <p className="mt-1">可用證據至少 2 項，正向證據至少達可用數的 3 項門檻；LAGGARD（落後股）、P4_STOP（P4 停止觀察）、結構損壞、流動性失敗或資料可疑會排除。</p>

                <p className="mt-3 font-medium text-slate-300">新的 Early High Momentum（早期高動能）參數</p>
                <ul className="mt-1 list-disc space-y-1 pl-4">
                  <li>動能 ≥85；市場 RS ≥90；產業 RS ≥90；20 日報酬 ≤10%。</li>
                  <li>技術狀態為 early_turn（早期轉折）或 breakout（突破），法人動能為 accelerating（加速），產業輪動為 inflow（流入）或 cooling（降溫但仍可接受）。</li>
                  <li>題材 HIGH（高匹配）、角色 LEADER（領導股）且 leader_supports_theme（領導股支持題材）；資料信心 HIGH（高）、特徵覆蓋率 ≥90%。</li>
                  <li>啟動後歸入 Continuation（強勢延續）核心桶，直接建立 100,000 元 Starter（首次進場），不進 Opportunity（機會桶）追價。</li>
                </ul>

                <p className="mt-3 font-medium text-slate-300">其他 Continuation 買進 profile</p>
                <ul className="mt-1 list-disc space-y-1 pl-4">
                  <li><span className="text-slate-300">Early Reaccel（早期重新加速）：</span>動能 74–84、early_turn（早期轉折），RS 與排名改善支持重新加速。</li>
                  <li><span className="text-slate-300">Breakout Surge（突破爆發）／Breakout Confirmed（突破確認）：</span>突破、短期報酬、產業／市場 RS 與法人流向同步確認。</li>
                  <li><span className="text-slate-300">Sustained Breakout（持續突破）：</span>獨立領導股已形成持續突破，且趨勢效率、均線距離與排名改善仍健康。</li>
                  <li><span className="text-slate-300">Pullback Ride（強勢整理續抱）：</span>強勢股整理後仍維持高相對強度與可接受的高點距離。</li>
                </ul>

                <p className="mt-3 font-medium text-slate-300">Pullback Recovery（拉回回穩）何時買？</p>
                <p className="mt-1">先只記錄 WATCH（觀察）：魚尾 Day 2–7、episode 報酬（本輪價格路徑報酬）-15% 至 -4%、動能 ≥55 且 P4 未停止。只有在相對低點回升 ≥3 個百分點、今日收盤高於前日、動能 ≥60 且沒有惡化超過 2 分，並且最近 4 個交易日內有有效觀察，才用 Pullback（拉回桶）買進。</p>

                <p className="mt-3 font-medium text-slate-300">不買的原因</p>
                <p className="mt-1">證據不足、沒有任何 profile（進場型態）、尚未完成 Pullback（拉回）回穩、不是新的魚尾 Day 1、P4_STOP（P4 停止觀察）或硬排除、ETF（指數型基金）／不在魚尾 universe（候選範圍）、已有持股、資料品質可疑，都會記錄為不買或只觀察。符合條件但目前已持有 6 檔時，才會依即時輪動條件評估是否以新候選取代較弱持股；現金餘額本身不會阻止固定 100,000 元交易。</p>

                <p className="mt-3 font-medium text-slate-300">賣出條件與優先序（Exit conditions）</p>
                <ul className="mt-1 list-disc space-y-1 pl-4">
                  <li><span className="text-slate-300">停損／風險：</span>Starter 實際持倉 ≤ -5% 快速停損；未通過延續確認就出場；一般確認後 Continuation ≤ -8%；Profile 直接進場 ≤ -12%；Pullback ≤ -8%。</li>
                  <li><span className="text-slate-300">失效出場：</span>P4_STOP（停止觀察）、OFFICIAL_EXIT（魚尾週期結束），或 Pullback 回穩後 4 個交易日內跌破觀察低點。</li>
                  <li><span className="text-slate-300">移動停利：</span>部位獲利曾達 +10% 後，若收盤價從最高收盤回落 ≥6%（Profile 直接進場為 ≥12%）就出場。</li>
                  <li><span className="text-slate-300">直接停利：</span>實際獲利 ≥25%，且至少 3 個弱化訊號，其中必須包含 P4 CAUTION、技術狀態弱化、動能階段弱化或報告負面決策之一。</li>
                  <li><span className="text-slate-300">獲利轉弱換股：</span>實際獲利 ≥25%、至少 2 個弱化訊號，且有合格、非 extended chase（過度追價）的新候選股，才賣出並換股。</li>
                  <li><span className="text-slate-300">小利潤保護：</span>實際獲利 10–11%，至少 4 個弱化訊號且包含主要弱化訊號才停利；5–9% 目前不自動停利。</li>
                  <li><span className="text-slate-300">容量輪動：</span>持股滿 6 檔時，符合候選與弱勢部位條件才會進行一般 Continuation 輪動。</li>
                  <li>公司行動或價格資料可疑時，當天暫停判斷，避免誤買誤賣。</li>
                </ul>
                <p className="mt-2 text-slate-500">所有訊號都在收盤後產生；BUY 使用下一交易日最高價模擬成交，SELL 使用下一交易日最低價模擬成交。線上「下一交易日動作」是待執行訊號，不是已成交。現金欄位只保留會計紀錄，不是進場門檻；週期損益以每筆交易的固定 100,000 元成本計算。</p>
              </div>
              <div className="rounded-lg border border-emerald-900/50 bg-emerald-950/20 p-3">
                <p className="font-semibold text-emerald-200">202611（市場風險分層版）</p>
                <p className="mt-2 font-medium text-slate-300">這套策略在做什麼？</p>
                <p className="mt-1">它沿用 Dual-Engine 的 Continuation 與 Pullback Recovery 選股，再依大盤狀態調整買進門檻，避免在大跌期間把一般候選誤當成可買進訊號。</p>
                <ul className="mt-1 list-disc space-y-1 pl-4">
                  <li><span className="text-slate-300">正常盤：</span>照原本 Dual-Engine 條件選股。</li>
                  <li><span className="text-slate-300">警戒／防守盤：</span>只保留高證據、強相對強度的 Continuation，限制每日新進場數量。</li>
                  <li><span className="text-slate-300">Risk-off：</span>停止一般新增部位，只允許高品質抗跌突破例外；Pullback Recovery 不進場。</li>
                  <li><span className="text-slate-300">反彈初期：</span>先恢復少量部位，確認市場重新轉強後才恢復正常容量。</li>
                </ul>
                <p className="mt-2 font-medium text-slate-300">大盤與個股的最後決策</p>
                <p className="mt-1">P3 的個股推薦只是候選層；最終是否建立 BUY／ADD，還要通過市場風險層。即使個股顯示 RECOMMEND，Risk-off 時仍可能被記錄為 WATCH 而不建立買單。</p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950/30 p-3 lg:col-span-2">
                <p className="font-semibold text-slate-300">兩套策略共用的回測／模擬成交方式</p>
                <ul className="mt-1 grid gap-x-6 gap-y-1 sm:grid-cols-2">
                  <li>晚上收盤後才產生訊號，所以 BUY／ADD 使用下一個交易日的最高價模擬成交。</li>
                  <li>SELL 也是晚上產生，所以使用下一個交易日的最低價模擬成交。</li>
                  <li>每次 ADD 都會增加投入成本，持倉報酬以新的加權平均成本計算。</li>
                  <li>回測區間最後一天會強制結算；歷史回放可用日期選擇器查看任意已累積的交易日區間。</li>
                </ul>
                <p className="mt-2 text-slate-500">簡單說：v1 是原始 Dual-Engine；202611 是加上市場風險分層的正式版本。兩者都保留歷史循環與每日交易明細。</p>
              </div>
            </div>
          )}
        </section>

        <p className="mt-3 rounded-lg border border-sky-800/40 bg-sky-950/20 p-3 text-xs leading-5 text-sky-200">
          <strong>重要</strong>
          ：以下「下一交易日動作」是收盤後根據今天資料做出的決策，代表「預計執行」，不是「已經
          成交」——實際成交要等下一個交易日行情出來，用當天最高價（買）／最低價（賣）模擬。
        </p>
      </header>

      {loading && <p className="text-sm text-slate-500">正在載入模擬交易資料…</p>}
      {error && (
        <p className="rounded border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-100">{error}</p>
      )}

      {portfolio && (
        <>
          <section className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-7">
            <StatBox label="總權益" value={formatMoney(portfolio.total_equity)} />
            <StatBox
              label="目前循環報酬"
              value={formatPct(portfolio.total_return_pct)}
              tone={returnTone(portfolio.total_return_pct)}
            />
            <StatBox
              label="歷史回放報酬"
              value={historyLoading ? "載入中" : formatPct(latestHistoricalPeriod?.period_return_pct)}
              tone={returnTone(latestHistoricalPeriod?.period_return_pct)}
            />
            <StatBox label="現金" value={formatMoney(portfolio.cash)} />
            <StatBox label="持股數" value={`${portfolio.position_count} / ${portfolio.max_stocks}`} />
            <StatBox
              label="單位數"
              value={
                portfolio.max_total_units === null
                  ? `${portfolio.total_units}（無上限）`
                  : `${portfolio.total_units} / ${portfolio.max_total_units}`
              }
            />
            <StatBox
              label="已實現損益"
              value={formatMoney(portfolio.realized_pnl_cumulative)}
              tone={returnTone(portfolio.realized_pnl_cumulative)}
            />
          </section>
          <p className="mt-2 text-[11px] text-slate-500">
            {portfolio.as_of_trade_date && (
              <>資料截至 {portfolio.as_of_trade_date}・起始本金 {formatMoney(portfolio.initial_capital)} 元・</>
            )}
            {portfolio.cycle_length_weeks !== null ? (
              <>
                第 {portfolio.cycle_number} 個循環
                {portfolio.cycle_weeks_elapsed !== null && (
                  <>（第 {portfolio.cycle_weeks_elapsed} / {portfolio.cycle_length_weeks} 個交易週）</>
                )}
              </>
            ) : (
              <>無強制循環重置</>
            )}
            {portfolio.max_position_exposure_pct !== null && (
              <>・單檔曝險上限 {(portfolio.max_position_exposure_pct * 100).toFixed(0)}%</>
            )}
          </p>
          <div className="mt-3">
            <StrategyConfigCard
              title={`目前第 ${portfolio.cycle_number} 循環的參數組合`}
              config={portfolio.strategy_config}
              hash={portfolio.strategy_config_hash}
            />
          </div>

          <section className="mt-6">
            <h2 className="mb-2 text-sm font-semibold text-slate-200">下一交易日動作</h2>
            {actions.length === 0 ? (
              <p className="rounded-lg border border-slate-800 bg-slate-900/50 p-4 text-sm text-slate-500">
                今日沒有需要調整的部位——目前策略建議：維持現有 Portfolio。
              </p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-2">
                {actions.map((a) => (
                  <ActionCard key={a.id} action={a} />
                ))}
              </div>
            )}
          </section>

          <section className="mt-6">
            <h2 className="mb-2 text-sm font-semibold text-slate-200">
              目前持倉（{portfolio.positions.length}）
            </h2>
            {portfolio.positions.length === 0 ? (
              <p className="rounded-lg border border-slate-800 bg-slate-900/50 p-4 text-sm text-slate-500">
                目前沒有持倉。
              </p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-2">
                {portfolio.positions.map((pos) => (
                  <article
                    key={pos.stock_id}
                    className="rounded-lg border border-slate-800 bg-slate-900/50 p-3"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-slate-100">
                        <span className="font-mono">{pos.stock_id}</span> {pos.stock_name}
                      </span>
                      <span className={`text-sm font-semibold ${returnTone(pos.unrealized_return_pct)}`}>
                        {formatPct(pos.unrealized_return_pct)}
                      </span>
                    </div>
                    <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-slate-400">
                      <span>{pos.units} 單位</span>
                      <span>成本 {pos.average_entry_price.toFixed(2)}</span>
                      <span>現價 {pos.latest_close?.toFixed(2) ?? "—"}</span>
                      <span>未實現損益 {formatMoney(pos.unrealized_pnl)}</span>
                    </div>
                    <p className="mt-2 text-[11px] text-slate-500">首次買進 {pos.first_entry_execution_date}</p>
                  </article>
                ))}
              </div>
            )}
          </section>

          <section className="mt-6 rounded-lg border border-slate-800">
            <button
              type="button"
              onClick={() => setHistoryCollapsed((collapsed) => !collapsed)}
              aria-expanded={!historyCollapsed}
              className="flex w-full items-center justify-between gap-2 p-3 text-left"
            >
              <span className="flex items-center gap-2 text-sm font-semibold text-slate-200">
                <span aria-hidden className="shrink-0 text-slate-400">{historyCollapsed ? "▸" : "▾"}</span>
                {historyPeriods
                  ? `歷史交易區間（${historyPeriods.periods.length} 個已結算循環）`
                  : "歷史交易區間"}
              </span>
              <span className="shrink-0 text-xs text-slate-500">
                {historyCollapsed ? "點擊展開" : historyPeriods ? "點開區間查看 5 個交易週" : "收合"}
              </span>
            </button>

            {!historyCollapsed && (
              <div className="border-t border-slate-800 p-3">
                <p className="mb-3 text-xs leading-5 text-slate-500">
                  這裡只顯示已完成結算的 5 個交易週循環；目前尚未結算的新循環不會混進歷史區。
                  每個區間一列，點開後再查看該區間的每日權益、成交動作與完成交易。
                </p>
                {historyLoading && <p className="text-sm text-slate-500">正在載入歷史回放…</p>}
                {historyError && (
                  <p className="rounded border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-100">
                    {historyError}
                  </p>
                )}
                {!historyLoading && !historyError && historyPeriods && historyPeriods.periods.length === 0 && (
                  <p className="rounded-lg border border-slate-800 bg-slate-900/50 p-4 text-sm text-slate-500">
                    目前還沒有已完成結算的歷史區間。
                  </p>
                )}
                {!historyLoading && !historyError && historyPeriods && historyPeriods.periods.length > 0 && (
                  <div className="overflow-hidden rounded-lg border border-slate-800">
                    <div className="grid grid-cols-[auto_1fr_auto_auto_auto_auto] gap-2 bg-slate-900 px-3 py-2 text-[10px] text-slate-500 sm:gap-4">
                      <span />
                      <span>已結算區間</span>
                      <span>交易日（含結算）</span>
                      <span>報酬</span>
                      <span>勝率</span>
                      <span className="text-right">成交動作</span>
                    </div>
                    {historyPeriods.periods.map((period) => {
                      const periodKey = `${period.start_date}-${period.end_date}`
                      return (
                        <HistoryPeriodRow
                          key={periodKey}
                          period={period}
                          expanded={expandedHistoryPeriod === periodKey}
                          onToggle={() => {
                            setExpandedHistoryPeriod((current) => current === periodKey ? null : periodKey)
                            setExpandedHistoryDay(null)
                          }}
                          expandedDay={expandedHistoryPeriod === periodKey ? expandedHistoryDay : null}
                          onToggleDay={(tradeDate) => setExpandedHistoryDay((current) => current === tradeDate ? null : tradeDate)}
                        />
                      )
                    })}
                  </div>
                )}
              </div>
            )}
          </section>
        </>
      )}
    </main>
  )
}
