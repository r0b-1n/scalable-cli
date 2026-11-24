import { useState } from "react";
import { api } from "../../api/client";
import { useI18n } from "../../i18n";
import { useToast } from "../ui/Toast";
import type { AgentStrategy } from "../../api/types";
import Button from "../ui/Button";
import Input from "../ui/Input";
import Modal from "../ui/Modal";
import SegmentedControl from "../ui/SegmentedControl";
import Spinner from "../ui/Spinner";

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
const LIMITS = ["max_order_eur", "max_day_eur", "max_week_eur", "max_orders_per_day", "max_position_weight_pct"] as const;

interface Props {
  strategy: AgentStrategy;
  /** Fields in which this copy differs from the shipped template; empty if none. */
  behind: string[];
  onClose: () => void;
  onSaved: () => void;
}

/**
 * Edit what the owner decides per strategy. `live_enabled` is not here on
 * purpose: real money is switched on in the terminal (`sc-executor live on`,
 * `sc-research strategy set`), not with a click. sc-research validates.
 */
export default function StrategyModal({ strategy, behind, onClose, onSaved }: Props) {
  const { t } = useI18n();
  const a = t.agents;
  const { push } = useToast();
  const [enabled, setEnabled] = useState(strategy.enabled);
  const [mode, setMode] = useState(strategy.approval_mode);
  const [budget, setBudget] = useState(String(strategy.budget_eur));
  const [reinvest, setReinvest] = useState(strategy.reinvest_profits);
  const [limits, setLimits] = useState<Record<string, string>>(
    Object.fromEntries(LIMITS.map((k) => [k, String(strategy.limits[k])]))
  );
  const [days, setDays] = useState(strategy.schedule.days);
  const [times, setTimes] = useState(strategy.schedule.times.join(", "));
  const [playbook, setPlaybook] = useState(strategy.playbook);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.agentsStrategySet(strategy.id, {
        enabled,
        approval_mode: mode,
        budget_eur: Number(budget),
        reinvest_profits: reinvest,
        limits: Object.fromEntries(LIMITS.map((k) => [k, Number(limits[k])])),
        schedule: { days: DAYS.filter((d) => days.includes(d)), times: times.split(",").map((s) => s.trim()).filter(Boolean) },
        playbook,
      });
      push({ tone: "success", title: t.common.saved });
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  const adopt = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.agentsStrategyAdopt(strategy.id);
      push({ tone: "success", title: t.common.saved });
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal isOpen onClose={onClose} title={strategy.name} maxWidth="max-w-2xl">
      <div className="space-y-4">
        {behind.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-bg-card p-3">
            <p className="min-w-0 flex-1 text-xs text-text-secondary">
              {a.templateDiffers} ({behind.join(", ")}). {a.adoptHint}
            </p>
            <Button size="sm" variant="secondary" onClick={adopt} disabled={saving}>
              {a.adoptTemplate}
            </Button>
          </div>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="flex cursor-pointer items-center gap-2 text-sm text-text-primary">
            <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
            {a.enabled}
          </label>
          <SegmentedControl
            options={[
              { value: "manual", label: a.modes.manual },
              { value: "auto", label: a.modes.auto },
            ]}
            value={mode}
            onChange={setMode}
          />
        </div>
        {mode === "auto" && <p className="text-xs text-text-secondary">{a.autoHint}</p>}

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <Input label={a.budget} inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value)} />
          {LIMITS.map((k) => (
            <Input
              key={k}
              label={a.limitLabels[k]}
              inputMode="decimal"
              value={limits[k]}
              onChange={(e) => setLimits({ ...limits, [k]: e.target.value })}
            />
          ))}
        </div>

        <div className="space-y-1">
          <label className="flex cursor-pointer items-center gap-2 text-sm text-text-primary">
            <input type="checkbox" checked={reinvest} onChange={(e) => setReinvest(e.target.checked)} />
            {a.reinvest}
          </label>
          <p className="text-xs text-text-secondary">{a.reinvestHint}</p>
        </div>

        <div className="space-y-2">
          <p className="text-xs font-medium text-text-secondary">{a.schedule}</p>
          <div className="flex flex-wrap gap-1.5">
            {DAYS.map((d) => (
              <Button
                key={d}
                size="sm"
                variant={days.includes(d) ? "primary" : "secondary"}
                aria-pressed={days.includes(d)}
                onClick={() => setDays(days.includes(d) ? days.filter((x) => x !== d) : [...days, d])}
              >
                {a.days[d]}
              </Button>
            ))}
          </div>
          <Input label={a.times} placeholder="09:30, 15:00" value={times} onChange={(e) => setTimes(e.target.value)} />
        </div>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-text-secondary">{a.playbook}</span>
          <textarea
            className="h-40 w-full rounded-xl border border-border bg-bg-card p-3 text-sm text-text-primary"
            value={playbook}
            onChange={(e) => setPlaybook(e.target.value)}
          />
        </label>

        {error && (
          <div className="rounded-lg border border-negative/20 bg-negative/10 p-3">
            <p className="whitespace-pre-line text-xs text-negative">{error}</p>
          </div>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose} disabled={saving}>
            {t.common.cancel}
          </Button>
          <Button onClick={save} disabled={saving}>
            {saving ? <Spinner size={16} className="mr-2" /> : null}
            {t.common.apply}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
