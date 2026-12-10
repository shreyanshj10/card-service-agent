import "./app.css";
import { CreditCard, Moon, Sun, TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { Notice } from "../components/ui";
import { ConversationView } from "../features/conversation/ConversationView";
import { EvaluationsView } from "../features/evaluations/EvaluationsView";
import { OperationsView } from "../features/operations/OperationsView";
import { useFetch } from "../lib/useFetch";

const VIEWS = {
  conversation: "Conversation",
  evaluations: "Evaluations",
  operations: "Operations",
} as const;
type View = keyof typeof VIEWS;

const currentView = (): View => {
  const name = window.location.hash.slice(1);
  return name in VIEWS ? (name as View) : "conversation";
};

export function App() {
  const [view, setView] = useState(currentView);
  const [theme, toggleTheme] = useTheme();
  const { data: health, error } = useFetch(api.health);

  useEffect(() => {
    const onHashChange = () => setView(currentView());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">
            <CreditCard size={17} aria-hidden />
          </span>
          <span className="brand-name">Card service agent</span>
        </div>
        <nav className="nav" aria-label="Main">
          {Object.entries(VIEWS).map(([key, label]) => (
            <a key={key} href={`#${key}`} aria-current={view === key ? "page" : undefined}>
              {label}
            </a>
          ))}
        </nav>
        <div className="topbar-end">
          <button
            className="icon-button"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Use light theme" : "Use dark theme"}
          >
            {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
          </button>
        </div>
      </header>

      <div role="status">
        {health && !health.model_configured && (
          <div className="banner">
            <TriangleAlert size={15} aria-hidden />
            No Anthropic key is set, so every question is handed to a person. Add ANTHROPIC_API_KEY
            to backend/.env and restart.
          </div>
        )}
      </div>

      <main>
        {error ? (
          <Notice title="The service is not reachable">
            Start it with <code>uv run card-agent serve</code>, then reload this page.
          </Notice>
        ) : (
          <>
            {/* Kept mounted, so that looking at another view does not lose the conversation. */}
            <div className="app-view" hidden={view !== "conversation"}>
              <ConversationView />
            </div>
            {view === "evaluations" && <EvaluationsView />}
            {view === "operations" && <OperationsView />}
          </>
        )}
      </main>
    </div>
  );
}

function useTheme() {
  const [theme, setTheme] = useState(
    () =>
      localStorage.getItem("theme") ??
      (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"),
  );
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("theme", theme);
  }, [theme]);
  return [theme, () => setTheme(theme === "dark" ? "light" : "dark")] as const;
}
