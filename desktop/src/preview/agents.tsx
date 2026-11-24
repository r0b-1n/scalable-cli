/**
 * The Agents screen in a plain browser, for looking at it without the app:
 * `npm run dev`, then http://localhost:1420/preview.html (`?tab=approvals|journal|scorecard|runs`
 * opens another tab).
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

mockIPC((command, args) => {
  const input = (args ?? {}) as Record<string, unknown>;
  switch (command) {
    case "agents_overview":
      return { status: fixture.status, strategies: fixture.strategies, running: null };
    case "agents_proposals":
      return fixture.proposals;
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

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <LanguageProvider>
      <ToastProvider>
        <main className="mx-auto max-w-6xl p-8">
          <Agents initialTab={(new URLSearchParams(location.search).get("tab") as Tab | null) ?? "strategies"} />
        </main>
      </ToastProvider>
    </LanguageProvider>
  </React.StrictMode>
);
