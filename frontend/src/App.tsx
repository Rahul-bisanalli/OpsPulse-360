import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

type Role = "executive" | "operations";
type Page =
  | "Executive"
  | "Operations"
  | "Real-time"
  | "Sales"
  | "Customers"
  | "Inventory"
  | "Delivery"
  | "Marketing"
  | "Forecasts & anomalies"
  | "Alert center"
  | "Pipeline & data quality";
type RecordRow = Record<string, unknown>;

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
const pages: Page[] = [
  "Executive",
  "Operations",
  "Real-time",
  "Sales",
  "Customers",
  "Inventory",
  "Delivery",
  "Marketing",
  "Forecasts & anomalies",
  "Alert center",
  "Pipeline & data quality",
];
const endpoints: Record<Page, string> = {
  Executive: "/api/v1/dashboard/kpis",
  Operations: "/api/v1/inventory?at_risk=true",
  "Real-time": "/api/v1/live",
  Sales: "/api/v1/revenue",
  Customers: "/api/v1/customers",
  Inventory: "/api/v1/inventory",
  Delivery: "/api/v1/delivery",
  Marketing: "/api/v1/marketing",
  "Forecasts & anomalies": "/api/v1/forecasts",
  "Alert center": "/api/v1/alerts",
  "Pipeline & data quality": "/api/v1/pipeline/health",
};

async function request(path: string, token: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json();
    throw new Error(body.detail ?? `Request failed (${response.status})`);
  }
  return response.json();
}

function display(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") return value.toLocaleString(undefined, { maximumFractionDigits: 2 });
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function rowsFrom(data: unknown): RecordRow[] {
  if (Array.isArray(data)) return data as RecordRow[];
  if (data && typeof data === "object") {
    const value = data as Record<string, unknown>;
    if (Array.isArray(value.items)) return value.items as RecordRow[];
    if (Array.isArray(value.metrics)) return value.metrics as RecordRow[];
    if (Array.isArray(value.runs)) return value.runs as RecordRow[];
    if (value.stream && typeof value.stream === "object") return [value.stream as RecordRow];
  }
  return [];
}

function Login({ onLogin }: { onLogin: (token: string, role: Role) => void }) {
  const [username, setUsername] = useState("executive");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Sign-in failed");
      onLogin(body.access_token, username as Role);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to sign in");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-shell">
      <form className="login-card" onSubmit={submit}>
        <div className="brand-mark">OP</div>
        <p className="eyebrow">RETAIL OPERATIONS INTELLIGENCE</p>
        <h1>OpsPulse 360</h1>
        <p className="muted">Sign in to your operations workspace.</p>
        <label>
          Role
          <select value={username} onChange={(event) => setUsername(event.target.value)}>
            <option value="executive">Executive</option>
            <option value="operations">Operations</option>
          </select>
        </label>
        <label>
          Demo password
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </label>
        {error && <p className="error-message" role="alert">{error}</p>}
        <button className="primary-button full-width" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <p className="login-help">Local demo credentials are set in your environment file.</p>
      </form>
    </main>
  );
}

function DataTable({
  rows,
  role,
  onAlertAction,
}: {
  rows: RecordRow[];
  role: Role;
  onAlertAction: (id: number, status: "ACKNOWLEDGED" | "RESOLVED") => void;
}) {
  if (!rows.length) return <div className="empty-state">No records available yet.</div>;
  const columns = Object.keys(rows[0]);
  return (
    <div className="table-scroll">
      <table>
        <thead><tr>{columns.map((column) => <th key={column}>{column.replaceAll("_", " ")}</th>)}
          {columns.includes("alert_id") && role === "operations" && <th>Actions</th>}
        </tr></thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={String(row.alert_id ?? row.order_id ?? row.metric_key ?? index)}>
              {columns.map((column) => (
                <td key={column}>
                  {column === "severity" || column === "status" ? (
                    <span className={`tag ${String(row[column]).toLowerCase()}`}>{display(row[column])}</span>
                  ) : display(row[column])}
                </td>
              ))}
              {columns.includes("alert_id") && role === "operations" && (
                <td className="actions">
                  {row.status === "OPEN" && <button onClick={() => onAlertAction(Number(row.alert_id), "ACKNOWLEDGED")}>Ack</button>}
                  {row.status !== "RESOLVED" && <button onClick={() => onAlertAction(Number(row.alert_id), "RESOLVED")}>Resolve</button>}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem("opspulse_token") ?? "");
  const [role, setRole] = useState<Role>(() => (sessionStorage.getItem("opspulse_role") as Role) ?? "executive");
  const [page, setPage] = useState<Page>("Executive");
  const [data, setData] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const endpoint = useMemo(() => endpoints[page], [page]);

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const result = await request(endpoint, token);
      setData(result);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load data");
    } finally {
      setLoading(false);
    }
  }, [endpoint, token]);

  useEffect(() => {
    void loadData();
    if (page !== "Real-time") return;
    const timer = window.setInterval(() => void loadData(), 3000);
    return () => window.clearInterval(timer);
  }, [loadData, page]);

  function signIn(nextToken: string, nextRole: Role) {
    sessionStorage.setItem("opspulse_token", nextToken);
    sessionStorage.setItem("opspulse_role", nextRole);
    setToken(nextToken);
    setRole(nextRole);
  }

  function signOut() {
    sessionStorage.removeItem("opspulse_token");
    sessionStorage.removeItem("opspulse_role");
    setToken("");
    setData(null);
  }

  async function alertAction(id: number, nextStatus: "ACKNOWLEDGED" | "RESOLVED") {
    try {
      await request(`/api/v1/alerts/${id}`, token, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      await loadData();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to update alert");
    }
  }

  if (!token) return <Login onLogin={signIn} />;

  const metricObject = data && typeof data === "object" ? data as Record<string, unknown> : {};
  const records = rowsFrom(data);
  const isKpiPage = page === "Executive";
  const isForecastPage = page === "Forecasts & anomalies";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark small">OP</div>
          <div><strong>OpsPulse</strong><span>360° command</span></div>
        </div>
        <div className="nav-section">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {pages.map((item) => (
            <button key={item} className={page === item ? "nav-item active" : "nav-item"} onClick={() => setPage(item)}>
              <span className="nav-dot" />{item}
              {item === "Alert center" && <span className="nav-count">●</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="connection"><span /> API workspace</div>
          <button className="signout-button" onClick={signOut}>Sign out · {role}</button>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div><span className="eyebrow">OPSPULSE 360 / {role.toUpperCase()}</span><h1>{page}</h1></div>
          <div className="topbar-right">
            <span className="live-indicator"><i /> {page === "Real-time" ? "LIVE · refreshes every 3s" : "Connected"}</span>
            <button className="refresh-button" onClick={() => void loadData()}>Refresh</button>
          </div>
        </header>

        <section className="page-content">
          {error && <div className="error-banner" role="alert">{error}</div>}
          {loading && !data && <div className="empty-state">Loading workspace data…</div>}

          {isKpiPage && data !== null && (
            <div className="metric-grid">
              {Object.entries(metricObject).map(([key, value]) => (
                <article className="metric-card" key={key}>
                  <span>{key.replaceAll("_", " ")}</span>
                  <strong>{display(value)}</strong>
                  <small>Current analytical store</small>
                </article>
              ))}
            </div>
          )}

          {page === "Operations" && <p className="section-lead">At-risk inventory needing operational review.</p>}
          {page === "Real-time" && (
            <>
              <p className="section-lead">Stream-derived event windows from the processor. Late records remain in Bronze but are excluded from current windows.</p>
              {records.map((item) => (
                <article className="live-card" key={String(item.metric_key)}>
                  <div><span className="eyebrow">{String(item.metric_key)}</span><strong>{display(item.metric_value)}</strong></div>
                  <span>Window ended {display(item.window_ended_at)}</span>
                </article>
              ))}
            </>
          )}

          {isForecastPage && (
            <div className="subtabs">
              <button onClick={() => void request("/api/v1/forecasts?metric=revenue", token).then(setData).catch((e) => setError(String(e)))}>Revenue forecast</button>
              <button onClick={() => void request("/api/v1/forecasts?metric=units", token).then(setData).catch((e) => setError(String(e)))}>Demand forecast</button>
              <button onClick={() => void request("/api/v1/anomalies", token).then(setData).catch((e) => setError(String(e)))}>Anomalies & drivers</button>
            </div>
          )}

          {data !== null && !isKpiPage && page !== "Real-time" && (
            <>
              {page === "Pipeline & data quality" && metricObject.stream && (
                <div className="metric-grid compact">
                  {Object.entries(metricObject.stream as Record<string, unknown>).map(([key, value]) => (
                    <article className="metric-card" key={key}><span>{key.replaceAll("_", " ")}</span><strong>{display(value)}</strong></article>
                  ))}
                </div>
              )}
              <DataTable rows={records} role={role} onAlertAction={alertAction} />
            </>
          )}
        </section>
      </main>
    </div>
  );
}

export default App;
