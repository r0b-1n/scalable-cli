/**
 * The Agents screen in a plain browser, for looking at it without the app:
 * `npm run dev`, then http://localhost:1420/preview.html (`?tab=approvals|journal|scorecard|runs`
 * opens another tab, `&row=2` then clicks the second row of its first table, which opens the
 * dialog behind it, and `&press=<text>` then presses the button with that text: here every
 * action is refused, which shows how the dialog reports a failure; with `&answer=executed` or
 * `&answer=unknown` an approval is answered with that status instead, still without any order).
 *
 * Every backend command is answered from `agents.fixture.json`, recorded from
 * paper runs against the local mock. Commands that would change something
 * (approve, reject, resolve, kill switch, start a run, edit a strategy) fail
 * with a message: this page can not trade. It is not part of the app bundle.
 */
import React from "react";
import ReactDOM from "react-dom/client";
import { mockIPC } from "@tauri-apps/api/mocks";
import Agents, { type Tab } from "../components/agents/Agents";
import { ToastProvider } from "../components/ui/Toast";
import { LanguageProvider } from "../i18n";
import fixture from "./agents.fixture.json";
import "../styles.css";

const journal: Record<string, unknown> = { ratings: fixture.ratings, orders: fixture.orders, runs: fixture.runs, proposals: fixture.proposals };
let waiting = fixture.proposals; // an approval answered "executed" leaves the queue, as it would in the journal

const answer = new URLSearchParams(location.search).get("answer");

mockIPC((command, args) => {
  const input = (args ?? {}) as Record<string, unknown>;
  if (command === "agents_proposal_approve" && answer) {
    if (answer === "executed") waiting = waiting.filter((p) => p.id !== input.id);
    return { proposal_id: input.id, status: answer, order_id: answer === "executed" ? "order-preview" : null, reason: null };
  }
  switch (command) {
    case "agents_overview":
      return { status: fixture.status, strategies: fixture.strategies, outdated: { "momentum-trend": ["playbook"] }, running: null };
    case "agents_proposals":
      return waiting;
    case "agents_journal":
      return journal[String(input.view)] ?? [];
    case "agents_scorecard":
      return fixture.scorecard;
    case "agents_proposal_show":
      return fixture.show;
    case "agents_run_log":
      return fixture.log;
    default:
      throw new Error(`Preview: "${command}" is not available here. Nothing was changed.`);
  }
});

const query = new URLSearchParams(location.search);
const row = Number(query.get("row"));
if (row > 0) {
  // After the first answers have rendered. Good enough for a preview; nothing waits on it.
  setTimeout(() => document.querySelectorAll<HTMLElement>("tbody tr")[row - 1]?.click(), 1200);
}
const press = query.get("press");
if (press) {
  setTimeout(() => [...document.querySelectorAll<HTMLElement>("button")].find((b) => b.textContent?.includes(press))?.click(), 3000);
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <LanguageProvider>
      <ToastProvider>
        <main className="mx-auto max-w-6xl p-8">
          <Agents initialTab={(query.get("tab") as Tab | null) ?? "strategies"} />
        </main>
      </ToastProvider>
    </LanguageProvider>
  </React.StrictMode>
);
