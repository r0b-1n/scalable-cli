import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Bot, LineChart, OctagonX, Play } from "lucide-react";
import { api } from "../../api/client";
import { useAppStore } from "../../store/appStore";
import { useI18n } from "../../i18n";
import { useToast } from "../ui/Toast";
import { formatCurrency, formatDateTime, formatPercent } from "../../lib/format";
import type {
  AgentOrder,
  AgentProposal,
  AgentRating,
  AgentRun,
  AgentScorecard,
  AgentStrategy,
  AgentsOverview,
} from "../../api/types";
import Badge from "../ui/Badge";
import Button from "../ui/Button";
import DataTable, { type Column } from "../ui/DataTable";
import EmptyState from "../ui/EmptyState";
import Modal from "../ui/Modal";
import Spinner from "../ui/Spinner";
import Tabs from "../ui/Tabs";
import ProposalModal from "./ProposalModal";
import StrategyModal from "./StrategyModal";

export type Tab = "strategies" | "approvals" | "journal" | "scorecard" | "runs";

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** Log of one run; refreshed while the run is still going. */
function RunLog({ run, onClose }: { run: AgentRun; onClose: () => void }) {
  const [log, setLog] = useState("");
  useEffect(() => {
    const read = () =>
      api
        .agentsRunLog(run.id)
        .then((r) => setLog(r.log))
        .catch((err) => setLog(message(err)));
    read();
    if (run.status !== "running") return;
    const timer = setInterval(read, 3000);
    return () => clearInterval(timer);
  }, [run.id, run.status]);
  return (
    <Modal isOpen onClose={onClose} title={`${run.strategy_id} #${run.id}`} maxWidth="max-w-3xl">
      <pre className="max-h-[65vh] overflow-auto whitespace-pre-wrap rounded-xl bg-bg-card p-4 text-xs text-text-secondary">
        {log || "…"}
      </pre>
    </Modal>
  );
}

export default function Agents({ initialTab = "strategies" }: { initialTab?: Tab }) {
  const { refreshToken } = useAppStore();
  const { t } = useI18n();
  const a = t.agents;
  const { push } = useToast();

  const [tab, setTab] = useState<Tab>(initialTab);
  const [overview, setOverview] = useState<AgentsOverview | null>(null);
  const [proposals, setProposals] = useState<AgentProposal[]>([]);
  const [ratings, setRatings] = useState<AgentRating[]>([]);
  const [orders, setOrders] = useState<AgentOrder[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [scorecard, setScorecard] = useState<AgentScorecard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [editing, setEditing] = useState<AgentStrategy | null>(null);
  const [proposal, setProposal] = useState<AgentProposal | null>(null);
  const [run, setRun] = useState<AgentRun | null>(null);
  const [chart, setChart] = useState<{ title: string; svg: string | null } | null>(null);

  const loadingNow = useRef(false);
  const load = useCallback(async () => {
    loadingNow.current = true;
    setError(null);
    try {
      const [o, p] = await Promise.all([api.agentsOverview(), api.agentsProposals()]);
      setOverview(o);
      setProposals(p);
      if (tab === "journal") {
        const [r, d] = await Promise.all([api.agentsJournal<AgentRating>("ratings"), api.agentsJournal<AgentOrder>("orders")]);
        setRatings(r);
        setOrders(d);
      } else if (tab === "scorecard") {
        setScorecard(await api.agentsScorecard());
      } else if (tab === "runs") {
        setRuns(await api.agentsJournal<AgentRun>("runs"));
      }
    } catch (err) {
      setError(message(err));
    } finally {
      loadingNow.current = false;
      setLoading(false);
    }
  }, [tab]);

  useEffect(() => {
    load();
  }, [load, refreshToken]);

  // A run changes the journal and the queue; follow it while it lasts and once after.
  const running = overview?.running ?? null;
  useEffect(() => {
    if (!running) return;
    // Skip a beat while an answer is outstanding: polls must not pile up behind slow Python.
    const timer = setInterval(() => {
      if (!loadingNow.current) load();
    }, 5000);
    return () => {
      clearInterval(timer);
      load();
    };
  }, [running, load]);

  const act = async (action: () => Promise<unknown>) => {
    try {
      await action();
    } catch (err) {
      push({ tone: "error", title: t.common.actionFailed, description: message(err) });
    }
    load();
  };

  const showChart = async (r: AgentRating) => {
    setChart({ title: r.name || r.isin, svg: null });
    try {
      const svg = await api.agentsChart(r.isin);
      setChart({ title: r.name || r.isin, svg });
    } catch (err) {
      setChart(null);
      push({ tone: "error", title: t.common.actionFailed, description: message(err) });
    }
  };

  const eur = (v: number | null | undefined) => (v == null ? "—" : formatCurrency(v));
  const security = (row: { name?: string | null; isin: string }) => (
    <div className="min-w-0">
      <p className="truncate text-sm font-medium text-text-primary">{row.name || row.isin}</p>
      <p className="text-2xs text-text-tertiary">{row.isin}</p>
    </div>
  );
  const sideBadge = (side: string) => (
    <Badge variant={side === "buy" ? "positive" : "negative"}>{side === "buy" ? t.security.buy : t.security.sell}</Badge>
  );

  const strategyColumns = useMemo<Column<AgentStrategy>[]>(
    () => [
      {
        key: "name",
        header: a.strategy,
        sortValue: (s) => s.name,
        cell: (s) => (
          <div>
            <p className="text-sm font-medium text-text-primary">{s.name}</p>
            <p className="text-2xs text-text-tertiary">{s.id}</p>
          </div>
        ),
      },
      {
        key: "state",
        header: t.transactions.colStatus,
        cell: (s) => (
          <div className="flex flex-wrap gap-1">
            <Badge variant={s.enabled ? "positive" : "default"}>{s.enabled ? a.enabled : a.disabled}</Badge>
            <Badge variant={s.approval_mode === "auto" ? "warning" : "default"}>{a.modes[s.approval_mode]}</Badge>
            {s.live_enabled && <Badge variant="negative">{a.live}</Badge>}
            {overview?.outdated?.[s.id] && <Badge variant="default">{a.templateBadge}</Badge>}
          </div>
        ),
      },
      { key: "budget", header: a.budget, align: "right", sortValue: (s) => s.budget_eur, cell: (s) => eur(s.budget_eur) },
      {
        key: "limits",
        header: a.limits,
        hideNarrow: true,
        cell: (s) => (
          <span className="text-xs text-text-secondary">
            {eur(s.limits.max_order_eur)} / {eur(s.limits.max_day_eur)} / {eur(s.limits.max_week_eur)}
          </span>
        ),
      },
      {
        key: "schedule",
        header: a.schedule,
        cell: (s) => (
          <span className="text-xs text-text-secondary">
            {s.schedule.days.map((d) => a.days[d as keyof typeof a.days] ?? d).join(" ")} · {s.schedule.times.join(", ")}
          </span>
        ),
      },
      {
        key: "run",
        header: "",
        align: "right",
        cell: (s) => (
          <Button
            size="sm"
            variant="secondary"
            disabled={!!running || overview?.status.kill_switch}
            onClick={(e) => {
              e.stopPropagation();
              act(() => api.agentsRun(s.id));
            }}
          >
            {running === s.id ? <Spinner size={14} className="mr-1.5" /> : <Play size={13} className="mr-1.5" />}
            {a.runNow}
          </Button>
        ),
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [a, t, running, overview?.status.kill_switch, overview?.outdated]
  );

  const proposalColumns = useMemo<Column<AgentProposal>[]>(
    () => [
      { key: "security", header: t.trade.rowSecurity, sortValue: (p) => p.name || p.isin, cell: security },
      { key: "side", header: a.side, cell: (p) => sideBadge(p.side) },
      {
        key: "size",
        header: a.size,
        align: "right",
        cell: (p) => (p.amount != null ? eur(p.amount) : `${p.shares} ${a.shares}`),
      },
      { key: "strategy", header: a.strategy, sortValue: (p) => p.strategy_id, cell: (p) => p.strategy_id },
      {
        key: "status",
        header: t.transactions.colStatus,
        cell: (p) => <Badge variant={p.status === "pending" ? "accent" : "warning"}>{a.statuses[p.status] ?? p.status}</Badge>,
      },
      {
        key: "created",
        header: a.created,
        hideNarrow: true,
        sortValue: (p) => p.created_at,
        cell: (p) => <span className="text-xs tabular-nums text-text-secondary">{formatDateTime(p.created_at)}</span>,
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [a, t]
  );

  const ratingColumns = useMemo<Column<AgentRating>[]>(
    () => [
      { key: "security", header: t.trade.rowSecurity, sortValue: (r) => r.name || r.isin, cell: security },
      { key: "score", header: a.score, align: "right", sortValue: (r) => r.score, cell: (r) => `${r.score}/5` },
      { key: "strategy", header: a.strategy, hideNarrow: true, sortValue: (r) => r.strategy_id, cell: (r) => r.strategy_id ?? "—" },
      {
        key: "thesis",
        header: a.thesis,
        cell: (r) => (
          <p className="line-clamp-2 max-w-md text-xs text-text-secondary" title={r.thesis}>
            {r.thesis}
          </p>
        ),
      },
      {
        key: "created",
        header: a.created,
        hideNarrow: true,
        sortValue: (r) => r.created_at,
        cell: (r) => <span className="text-xs tabular-nums text-text-secondary">{formatDateTime(r.created_at)}</span>,
      },
      {
        key: "chart",
        header: "",
        align: "right",
        cell: (r) => (
          <Button size="sm" variant="ghost" onClick={() => showChart(r)} aria-label={a.chart} title={a.chart}>
            <LineChart size={14} />
          </Button>
        ),
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [a, t]
  );

  const orderColumns = useMemo<Column<AgentOrder>[]>(
    () => [
      { key: "isin", header: "ISIN", sortValue: (o) => o.isin, cell: (o) => o.isin },
      { key: "side", header: a.side, cell: (o) => sideBadge(o.side) },
      { key: "shares", header: a.shares, align: "right", sortValue: (o) => o.shares, cell: (o) => o.shares },
      { key: "notional", header: a.volume, align: "right", sortValue: (o) => o.notional, cell: (o) => eur(o.notional) },
      { key: "strategy", header: a.strategy, sortValue: (o) => o.strategy_id, cell: (o) => o.strategy_id },
      {
        key: "created",
        header: a.created,
        sortValue: (o) => o.created_at,
        cell: (o) => <span className="text-xs tabular-nums text-text-secondary">{formatDateTime(o.created_at)}</span>,
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [a, t]
  );

  const pct = (v: number | null) => (v == null ? "—" : formatPercent(v));
  const moneyColumns = useMemo<Column<AgentScorecard["money"][number]>[]>(
    () => [
      { key: "strategy", header: a.strategy, sortValue: (m) => m.strategy_id, cell: (m) => m.strategy_id },
      { key: "orders", header: a.orders, align: "right", sortValue: (m) => m.orders, cell: (m) => m.orders },
      { key: "invested", header: a.invested, align: "right", sortValue: (m) => m.invested_eur, cell: (m) => eur(m.invested_eur) },
      { key: "realised", header: a.realised, align: "right", hideNarrow: true, sortValue: (m) => m.realised_eur, cell: (m) => eur(m.realised_eur) },
      { key: "gain", header: a.gain, align: "right", sortValue: (m) => m.gain_eur, cell: (m) => eur(m.gain_eur) },
      { key: "etf", header: a.etfInstead, align: "right", sortValue: (m) => m.etf_instead_gain_eur ?? 0, cell: (m) => eur(m.etf_instead_gain_eur) },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [a, t]
  );
  const scoreColumns = useMemo<Column<AgentScorecard["ratings"][number]>[]>(
    () => [
      { key: "strategy", header: a.strategy, sortValue: (r) => r.strategy_id, cell: (r) => r.strategy_id },
      { key: "score", header: a.score, align: "right", sortValue: (r) => r.score, cell: (r) => `${r.score}/5` },
      { key: "count", header: a.ratings, align: "right", sortValue: (r) => r.ratings, cell: (r) => r.ratings },
      { key: "return", header: a.sinceRating, align: "right", sortValue: (r) => r.mean_return_pct, cell: (r) => pct(r.mean_return_pct) },
      { key: "etf", header: a.vsEtf, align: "right", sortValue: (r) => r.mean_vs_etf_pct ?? 0, cell: (r) => pct(r.mean_vs_etf_pct) },
      { key: "up", header: a.shareUp, align: "right", hideNarrow: true, sortValue: (r) => r.up_pct, cell: (r) => `${r.up_pct}%` },
      { key: "age", header: a.ageDays, align: "right", hideNarrow: true, sortValue: (r) => r.mean_age_days, cell: (r) => r.mean_age_days },
    ],
    [a]
  );

  const runColumns = useMemo<Column<AgentRun>[]>(
    () => [
      { key: "id", header: "#", sortValue: (r) => r.id, cell: (r) => r.id },
      { key: "strategy", header: a.strategy, sortValue: (r) => r.strategy_id, cell: (r) => r.strategy_id },
      {
        key: "status",
        header: t.transactions.colStatus,
        cell: (r) => (
          <Badge variant={r.status === "finished" ? "positive" : r.status === "failed" ? "negative" : "accent"}>
            {a.statuses[r.status] ?? r.status}
          </Badge>
        ),
      },
      {
        key: "started",
        header: a.started,
        sortValue: (r) => r.started_at,
        cell: (r) => <span className="text-xs tabular-nums text-text-secondary">{formatDateTime(r.started_at)}</span>,
      },
      {
        key: "summary",
        header: a.summary,
        // The agent writes markdown; two clamped lines only need its emphasis marks gone.
        cell: (r) => <p className="line-clamp-2 max-w-lg text-xs text-text-secondary">{r.summary?.replace(/\*\*/g, "") ?? "—"}</p>,
      },
    ],
    [a, t]
  );

  const title = <h1 className="text-xl font-semibold tracking-tight text-text-primary">{a.title}</h1>;

  if (!overview) {
    return (
      <div className="space-y-8">
        {title}
        {loading ? (
          <div className="flex justify-center py-16">
            <Spinner size={22} />
          </div>
        ) : (
          <div className="space-y-4 py-16 text-center">
            <p className="mx-auto max-w-md whitespace-pre-line text-sm text-text-secondary">{error}</p>
            <Button variant="secondary" onClick={load}>
              {t.common.retry}
            </Button>
          </div>
        )}
      </div>
    );
  }

  const { status } = overview;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          {title}
          <span title={status.target}>
            <Badge variant={status.paper ? "positive" : "negative"}>{status.paper ? a.paper : a.live}</Badge>
          </span>
          {!status.paper && status.live_auto_enabled && <Badge variant="negative">{a.liveAuto}</Badge>}
          {running && (
            <span className="inline-flex items-center gap-1.5 text-xs text-text-secondary">
              <Spinner size={13} /> {a.running}: {running}
            </span>
          )}
        </div>
        <Button
          size="sm"
          variant={status.kill_switch ? "success" : "danger"}
          onClick={() => act(() => api.agentsKill(!status.kill_switch))}
        >
          <OctagonX size={14} className="mr-1.5" />
          {status.kill_switch ? a.killOff : a.killOn}
        </Button>
      </div>

      {status.kill_switch && (
        <div className="rounded-xl border border-negative/20 bg-negative/10 p-3 text-sm text-negative">{a.killActive}</div>
      )}
      {error && <div className="rounded-xl border border-negative/20 bg-negative/10 p-3 text-xs whitespace-pre-line text-negative">{error}</div>}

      <Tabs<Tab>
        value={tab}
        onChange={setTab}
        items={[
          { value: "strategies", label: a.strategies },
          { value: "approvals", label: a.approvals, badge: proposals.length || undefined },
          { value: "journal", label: a.journal },
          { value: "scorecard", label: a.scorecard },
          { value: "runs", label: a.runs },
        ]}
      />

      {tab === "strategies" && (
        <DataTable columns={strategyColumns} rows={overview.strategies} rowKey={(s) => s.id} onRowClick={setEditing} />
      )}
      {tab === "approvals" && (
        <DataTable
          columns={proposalColumns}
          rows={proposals}
          rowKey={(p) => String(p.id)}
          onRowClick={setProposal}
          empty={<EmptyState icon={<Bot size={20} />} title={a.noApprovals} description={a.noApprovalsHint} />}
        />
      )}
      {tab === "journal" && (
        <div className="space-y-8">
          <section className="space-y-3">
            <h2 className="text-sm font-medium text-text-primary">{a.ratings}</h2>
            <DataTable
              columns={ratingColumns}
              rows={ratings}
              rowKey={(r) => `${r.isin}-${r.created_at}`}
              empty={<EmptyState title={a.noRatings} />}
            />
          </section>
          <section className="space-y-3">
            <h2 className="text-sm font-medium text-text-primary">{a.orders}</h2>
            <DataTable
              columns={orderColumns}
              rows={orders}
              rowKey={(o) => `${o.proposal_id}-${o.order_id}`}
              empty={<EmptyState title={a.noOrders} />}
            />
          </section>
        </div>
      )}
      {tab === "scorecard" && (
        <div className="space-y-8">
          <p className="max-w-3xl text-xs text-text-secondary">{a.scorecardHint}</p>
          <section className="space-y-3">
            <h2 className="text-sm font-medium text-text-primary">{a.scorecardMoney}</h2>
            <DataTable
              columns={moneyColumns}
              rows={scorecard?.money ?? []}
              rowKey={(m) => m.strategy_id}
              empty={<EmptyState title={a.noOrders} />}
            />
          </section>
          <section className="space-y-3">
            <h2 className="text-sm font-medium text-text-primary">{a.scorecardRatings}</h2>
            <DataTable
              columns={scoreColumns}
              rows={scorecard?.ratings ?? []}
              rowKey={(r) => `${r.strategy_id}-${r.score}`}
              empty={<EmptyState title={a.noRatings} />}
            />
          </section>
        </div>
      )}
      {tab === "runs" && (
        <DataTable
          columns={runColumns}
          rows={runs}
          rowKey={(r) => String(r.id)}
          onRowClick={setRun}
          empty={<EmptyState title={a.noRuns} />}
        />
      )}

      {editing && (
        <StrategyModal
          strategy={editing}
          behind={overview.outdated?.[editing.id] ?? []}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            load();
          }}
        />
      )}
      {proposal && (
        <ProposalModal
          proposal={proposal}
          onClose={() => {
            setProposal(null);
            load();
          }}
        />
      )}
      {run && <RunLog run={run} onClose={() => setRun(null)} />}
      {chart && (
        <Modal isOpen onClose={() => setChart(null)} title={chart.title} maxWidth="max-w-4xl">
          {chart.svg ? (
            <img
              alt={chart.title}
              className="w-full rounded-xl bg-white"
              src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(chart.svg)}`}
            />
          ) : (
            <div className="flex justify-center py-16">
              <Spinner size={22} />
            </div>
          )}
        </Modal>
      )}
    </div>
  );
}
