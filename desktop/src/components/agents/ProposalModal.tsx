import { useEffect, useState } from "react";
import { api } from "../../api/client";
import { useI18n } from "../../i18n";
import { useToast } from "../ui/Toast";
import { formatCurrency, formatDateTime } from "../../lib/format";
import type { AgentProposal, AgentProposalDetail } from "../../api/types";
import Button from "../ui/Button";
import Modal from "../ui/Modal";
import Spinner from "../ui/Spinner";
import DisclosureView from "../trading/DisclosureView";

interface Props {
  proposal: AgentProposal;
  onClose: () => void;
}

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

/**
 * The owner's decision on one proposal. Opening it asks `sc-executor show`
 * for a fresh phase-1 preview; the order is only submitted from the confirm
 * button under that disclosure, with the confirmation id shown there.
 * A submission with an unknown outcome is settled against the broker's
 * transactions instead; no new preview is created for it.
 */
export default function ProposalModal({ proposal, onClose }: Props) {
  const { t } = useI18n();
  const a = t.agents;
  const { push } = useToast();
  const [detail, setDetail] = useState<AgentProposalDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .agentsProposalShow(proposal.id)
      .then(setDetail)
      .catch((err) => setError(message(err)));
  }, [proposal.id]);

  /** `submitted`: the action was phase 2, so anything but an order or an unknown outcome is a failure. */
  const finish = async (action: () => Promise<{ status: string; reason?: string | null }>, submitted = false) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const result = await action();
      const label = a.statuses[result.status] ?? result.status;
      if (submitted && result.status !== "executed" && result.status !== "unknown") {
        throw new Error(result.reason ? `${label}: ${result.reason}` : label);
      }
      const tone = result.status === "executed" ? "success" : result.status === "unknown" ? "warning" : "info";
      push({ tone, title: label, description: result.reason ?? undefined });
      onClose();
    } catch (err) {
      // Also as a toast: the dialog may have been closed while the request was running.
      push({ tone: "error", title: t.common.actionFailed, description: message(err) });
      setError(message(err));
      setBusy(false);
    }
  };

  const preview = detail?.preview;
  const transactions = detail?.transactions?.result.items;
  const reject = (
    <Button variant="secondary" disabled={busy} onClick={() => finish(() => api.agentsProposalReject(proposal.id))}>
      {a.reject}
    </Button>
  );

  return (
    <Modal isOpen onClose={busy ? () => {} : onClose} title={`${proposal.name || proposal.isin} · ${proposal.strategy_id}`} maxWidth="max-w-2xl">
      <div className="space-y-4">
        <div className="rounded-xl border border-border bg-bg-card p-3.5">
          <p className="text-2xs font-medium tracking-wide text-text-tertiary uppercase">{a.rationale}</p>
          <p className="mt-1 text-sm whitespace-pre-line text-text-primary">{proposal.rationale}</p>
        </div>

        {!detail && !error && (
          <div className="flex justify-center py-10">
            <Spinner size={22} />
          </div>
        )}

        {detail?.violations?.length ? (
          <div className="rounded-xl border border-warning/30 bg-warning/10 p-3.5">
            <p className="text-sm font-medium text-text-primary">{a.violations}</p>
            <ul className="mt-1 list-disc pl-5 text-xs text-text-secondary">
              {detail.violations.map((v) => (
                <li key={v}>{v}</li>
              ))}
            </ul>
          </div>
        ) : null}

        {detail?.blocked && (
          <div className="rounded-xl border border-negative/20 bg-negative/10 p-3.5 text-sm text-negative">
            {a.blocked}: {detail.blocked}
          </div>
        )}

        {preview && (
          <DisclosureView
            side={proposal.side}
            preview={preview}
            previewArgs={{
              side: proposal.side,
              isin: proposal.isin,
              amount: proposal.amount != null ? String(proposal.amount) : undefined,
              shares: proposal.shares != null ? String(proposal.shares) : undefined,
              orderType: proposal.order_type ?? undefined,
              limitPrice: proposal.limit_price != null ? String(proposal.limit_price) : undefined,
              stopPrice: proposal.stop_price != null ? String(proposal.stop_price) : undefined,
            }}
            acceptUnsuitable={false}
            onAcceptUnsuitableChange={() => {}}
            onBack={onClose}
            onSubmit={() => finish(() => api.agentsProposalApprove(proposal.id, preview.confirmation.id), true)}
            submitting={busy}
            error={error}
          />
        )}

        {transactions && (
          <div className="space-y-2">
            <p className="text-sm text-text-primary">{a.unknownHint}</p>
            {transactions.map((tx) => (
              <div key={tx.id} className="flex items-center justify-between gap-3 rounded-xl border border-border bg-bg-card p-3">
                <div className="min-w-0 text-xs text-text-secondary">
                  <p className="truncate text-sm text-text-primary">{tx.description}</p>
                  <p className="tabular-nums">
                    {formatDateTime(tx.last_event_datetime)} · {tx.side ?? tx.type} · {tx.quantity ?? "—"} ·{" "}
                    {tx.amount != null ? formatCurrency(tx.amount, tx.currency) : "—"} · {tx.status}
                  </p>
                </div>
                <Button size="sm" variant="secondary" disabled={busy} onClick={() => finish(() => api.agentsProposalResolve(proposal.id, tx.id))}>
                  {a.thisOrder}
                </Button>
              </div>
            ))}
            <div className="flex justify-end">
              <Button variant="danger" disabled={busy} onClick={() => finish(() => api.agentsProposalResolve(proposal.id))}>
                {a.notPlaced}
              </Button>
            </div>
          </div>
        )}

        {!preview && error && (
          <div className="rounded-lg border border-negative/20 bg-negative/10 p-3">
            <p className="whitespace-pre-line text-xs text-negative">{error}</p>
          </div>
        )}
        {proposal.status === "pending" && (detail || error) && <div className="flex justify-start">{reject}</div>}
      </div>
    </Modal>
  );
}
