
import { useEffect, useMemo, useState } from "react";

const API_URL = import.meta.env.VITE_API_BASE_URL ?? "";

const STATUS_OPTIONS = {
  complaints: ["open", "in_progress", "resolved", "closed"],
  services: ["pending", "confirmed", "in_progress", "completed", "cancelled"],
  testDrives: ["pending", "confirmed", "completed", "cancelled"],
};

function StatusBadge({ status }) {
  const colors = {
    open: "bg-red-100 text-red-700",
    pending: "bg-amber-100 text-amber-700",
    in_progress: "bg-blue-100 text-blue-700",
    confirmed: "bg-indigo-100 text-indigo-700",
    resolved: "bg-emerald-100 text-emerald-700",
    completed: "bg-green-100 text-green-700",
    closed: "bg-slate-200 text-slate-700",
    cancelled: "bg-gray-200 text-gray-700",
  };

  return (
    <span
      className={`rounded-full px-3 py-1 text-xs font-semibold ${
        colors[status] || "bg-gray-100 text-gray-700"
      }`}
    >
      {(status || "unknown").replaceAll("_", " ")}
    </span>
  );
}

function StatCard({ title, value, description }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-sm font-medium text-slate-500">{title}</p>
      <p className="mt-2 text-3xl font-bold text-slate-900">{value}</p>
      <p className="mt-1 text-xs text-slate-400">{description}</p>
    </div>
  );
}

function DataTable({ columns, rows, emptyMessage, onSelect }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200">
      <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
        <thead className="bg-slate-50">
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                className="whitespace-nowrap px-4 py-3 font-semibold text-slate-600"
              >
                {column.label}
              </th>
            ))}
            <th className="px-4 py-3 font-semibold text-slate-600">Action</th>
          </tr>
        </thead>

        <tbody className="divide-y divide-slate-100 bg-white">
          {rows.length === 0 ? (
            <tr>
              <td
                colSpan={columns.length + 1}
                className="px-4 py-10 text-center text-slate-500"
              >
                {emptyMessage}
              </td>
            </tr>
          ) : (
            rows.map((row) => (
              <tr key={row.id} className="hover:bg-slate-50">
                {columns.map((column) => (
                  <td
                    key={column.key}
                    className="whitespace-nowrap px-4 py-3 text-slate-700"
                  >
                    {column.render
                      ? column.render(row)
                      : row[column.key] ?? "—"}
                  </td>
                ))}

                <td className="px-4 py-3">
                  <button
                    onClick={() => onSelect(row)}
                    className="font-semibold text-blue-600 hover:text-blue-800"
                  >
                    View details
                  </button>
                </td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

export default function SupportDashboard() {
  const [complaints, setComplaints] = useState([]);
  const [services, setServices] = useState([]);
  const [testDrives, setTestDrives] = useState([]);

  const [activeTab, setActiveTab] = useState("overview");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");

  const [selectedRecord, setSelectedRecord] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [updating, setUpdating] = useState("");

  const [checkingAuth, setCheckingAuth] = useState(true);
  const [adminUser, setAdminUser] = useState(null);
  const [csrfToken, setCsrfToken] = useState("");
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);
  const [authMessage, setAuthMessage] = useState("");

  async function loadDashboard() {
    setLoading(true);
    setError("");

    try {
      const endpoints = [
        `${API_URL}/api/complaints?limit=500`,
        `${API_URL}/api/service-requests?limit=500`,
        `${API_URL}/api/test-drive-requests?limit=500`,
      ];

      const responses = await Promise.all(
        endpoints.map((url) => fetch(url, { credentials: "include" }))
      );

      for (const response of responses) {
        if (response.status === 401 || response.status === 403) {
          setAdminUser(null);
          setCsrfToken("");
          setAuthMessage("Your admin session has expired or is unauthorized. Please sign in again.");
          return;
        }
        if (!response.ok) {
          throw new Error(`Backend request failed (${response.status})`);
        }
      }

      const [complaintData, serviceData, testDriveData] = await Promise.all(
        responses.map((response) => response.json())
      );

      setComplaints(Array.isArray(complaintData) ? complaintData : []);
      setServices(Array.isArray(serviceData) ? serviceData : []);
      setTestDrives(Array.isArray(testDriveData) ? testDriveData : []);
    } catch (err) {
      setError(err.message || "Unable to load dashboard data.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;
    async function verifySession() {
      setCheckingAuth(true);
      try {
        const res = await fetch(`${API_URL}/api/auth/admin/me`, {
          credentials: "include",
        });
        if (!res.ok) {
          if (!cancelled) {
            setAdminUser(null);
            setCsrfToken("");
          }
          return;
        }
        const data = await res.json();
        if (!cancelled) {
          setAdminUser(data.admin || { username: "Admin" });
          setCsrfToken(data.csrf_token || "");
          await loadDashboard();
        }
      } catch {
        if (!cancelled) {
          setAdminUser(null);
          setCsrfToken("");
        }
      } finally {
        if (!cancelled) {
          setCheckingAuth(false);
        }
      }
    }
    verifySession();
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleAdminLogin(event) {
    event.preventDefault();
    setAuthMessage("");
    setLoginLoading(true);

    try {
      const response = await fetch(`${API_URL}/api/auth/admin/login`, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({
          username: loginUsername.trim(),
          password: loginPassword,
        }),
      });

      if (!response.ok) {
        const data = await response.json().catch(() => null);
        throw new Error(data?.detail || "Invalid username or password.");
      }

      const data = await response.json();
      setAdminUser(data.admin);
      setCsrfToken(data.csrf_token || "");
      setLoginPassword("");
      await loadDashboard();
    } catch (err) {
      setAuthMessage(err.message || "Unable to sign in.");
    } finally {
      setLoginLoading(false);
    }
  }

  async function handleAdminLogout() {
    try {
      await fetch(`${API_URL}/api/auth/admin/logout`, {
        method: "POST",
        credentials: "include",
        headers: {
          "X-CSRF-Token": csrfToken,
        },
      });
    } finally {
      setAdminUser(null);
      setCsrfToken("");
      setSelectedRecord(null);
      setComplaints([]);
      setServices([]);
      setTestDrives([]);
      setAuthMessage("You have been signed out.");
    }
  }

  async function updateStatus(type, record, newStatus) {
    if (!newStatus || newStatus === record.status) return;

    let endpoint;

    if (type === "complaint") {
      endpoint = `${API_URL}/api/complaints/${record.id}/status`;
    } else if (type === "service") {
      endpoint = `${API_URL}/api/service-requests/${record.id}/status`;
    } else if (type === "test-drive") {
      endpoint = `${API_URL}/api/test-drive-requests/${record.id}/status`;
    } else {
      setError("Unknown record type.");
      return;
    }

    setUpdating(`${type}-${record.id}`);
    setError("");

    try {
      const response = await fetch(endpoint, {
        method: "PATCH",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken,
        },
        body: JSON.stringify({ status: newStatus }),
      });

      if (response.status === 401 || response.status === 403) {
        setAdminUser(null);
        setCsrfToken("");
        setSelectedRecord(null);
        setAuthMessage("Session expired or unauthorized. Please sign in again.");
        return;
      }

      if (!response.ok) {
        const message = await response.text();
        throw new Error(message || "Status update failed.");
      }

      const updatedRecord = await response.json();

      setSelectedRecord({
        type,
        data: updatedRecord,
      });

      await loadDashboard();

      setSelectedRecord(null);
    } catch (err) {
      setError(err.message || "Could not update status.");
    } finally {
      setUpdating("");
    }
  }

  const filteredComplaints = useMemo(() => {
    return complaints.filter((item) => {
      const matchesSearch = `${item.id} ${item.customer_name} ${item.subject} ${item.phone}`
        .toLowerCase()
        .includes(search.toLowerCase());

      const matchesStatus =
        statusFilter === "all" || item.status === statusFilter;

      return matchesSearch && matchesStatus;
    });
  }, [complaints, search, statusFilter]);

  const filteredServices = useMemo(() => {
    return services.filter((item) => {
      const matchesSearch = `${item.id} ${item.customer_name} ${item.vehicle_model} ${item.phone}`
        .toLowerCase()
        .includes(search.toLowerCase());

      const matchesStatus =
        statusFilter === "all" || item.status === statusFilter;

      return matchesSearch && matchesStatus;
    });
  }, [services, search, statusFilter]);

  const filteredTestDrives = useMemo(() => {
    return testDrives.filter((item) => {
      const matchesSearch = `${item.id} ${item.customer_name} ${item.vehicle_model} ${item.phone}`
        .toLowerCase()
        .includes(search.toLowerCase());

      const matchesStatus =
        statusFilter === "all" || item.status === statusFilter;

      return matchesSearch && matchesStatus;
    });
  }, [testDrives, search, statusFilter]);

  const openComplaints = complaints.filter(
    (item) => item.status === "open"
  ).length;

  const activeComplaints = complaints.filter(
    (item) => item.status === "in_progress"
  ).length;

  const resolvedComplaints = complaints.filter((item) =>
    ["resolved", "closed"].includes(item.status)
  ).length;

  const pendingServices = services.filter(
    (item) => item.status === "pending"
  ).length;

  const pendingTestDrives = testDrives.filter(
    (item) => item.status === "pending"
  ).length;

  const navigation = [
    ["overview", "Overview"],
    ["complaints", "Complaints"],
    ["services", "Service Requests"],
    ["test-drives", "Test Drive Requests"],
  ];

  const dateText = (value) =>
    value ? new Date(value).toLocaleDateString() : "—";

  const complaintColumns = [
    { key: "id", label: "ID" },
    { key: "customer_name", label: "Customer" },
    { key: "phone", label: "Phone" },
    { key: "subject", label: "Subject" },
    {
      key: "status",
      label: "Status",
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "created_at",
      label: "Created",
      render: (row) => dateText(row.created_at),
    },
  ];

  const serviceColumns = [
    { key: "id", label: "ID" },
    { key: "customer_name", label: "Customer" },
    { key: "phone", label: "Phone" },
    { key: "vehicle_model", label: "Vehicle" },
    { key: "service_type", label: "Service Type" },
    { key: "preferred_date", label: "Preferred Date" },
    {
      key: "status",
      label: "Status",
      render: (row) => <StatusBadge status={row.status} />,
    },
  ];

  const testDriveColumns = [
    { key: "id", label: "ID" },
    { key: "customer_name", label: "Customer" },
    { key: "phone", label: "Phone" },
    { key: "vehicle_model", label: "Vehicle" },
    { key: "preferred_date", label: "Preferred Date" },
    { key: "preferred_location", label: "Location" },
    {
      key: "status",
      label: "Status",
      render: (row) => <StatusBadge status={row.status} />,
    },
  ];

  if (checkingAuth) {
    return (
      <div className="flex min-h-[70vh] items-center justify-center bg-slate-100 p-6">
        <div className="rounded-2xl bg-white px-8 py-6 text-sm font-medium text-slate-600 shadow-sm">
          Verifying administrator session...
        </div>
      </div>
    );
  }

  if (!adminUser) {
    return (
      <div className="flex min-h-[75vh] items-center justify-center bg-slate-100 px-4 py-12">
        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-lg">
          <p className="text-xs font-bold uppercase tracking-widest text-blue-700">
            TATA MOTORS • STAFF PORTAL
          </p>
          <h2 className="mt-2 text-2xl font-bold text-slate-900">
            Admin Dashboard Sign In
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Sign in with your staff credentials to manage complaints, service
            requests, and test drives.
          </p>

          {authMessage && (
            <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs font-medium text-amber-800">
              {authMessage}
            </div>
          )}

          <form onSubmit={handleAdminLogin} className="mt-6 space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                Username
              </label>
              <input
                type="text"
                required
                minLength={2}
                autoComplete="username"
                value={loginUsername}
                onChange={(e) => setLoginUsername(e.target.value)}
                placeholder="Enter staff username"
                className="w-full rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                Password
              </label>
              <input
                type="password"
                required
                minLength={4}
                autoComplete="current-password"
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                placeholder="Enter password"
                className="w-full rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none focus:border-blue-500"
              />
            </div>

            <button
              type="submit"
              disabled={loginLoading}
              className="w-full rounded-xl bg-blue-700 px-4 py-3 text-sm font-bold text-white transition hover:bg-blue-800 disabled:opacity-50"
            >
              {loginLoading ? "Signing in..." : "Sign In to Dashboard"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <header className="bg-slate-950 px-5 py-5 text-white shadow-lg">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-blue-300">
              TATA MOTORS • ADMIN ({adminUser.username})
            </p>
            <h1 className="mt-1 text-2xl font-bold">
              Customer Support Dashboard
            </h1>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={loadDashboard}
              disabled={loading}
              className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold hover:bg-blue-500 disabled:opacity-50"
            >
              {loading ? "Refreshing..." : "↻ Refresh Data"}
            </button>

            <button
              type="button"
              onClick={handleAdminLogout}
              className="rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-sm font-semibold text-slate-200 hover:bg-slate-800"
            >
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl gap-6 px-4 py-6 md:grid-cols-[220px_1fr]">
        <aside className="h-fit rounded-2xl bg-white p-3 shadow-sm">
          <p className="px-3 py-3 text-xs font-bold uppercase tracking-wider text-slate-400">
            Navigation
          </p>

          {navigation.map(([id, label]) => (
            <button
              key={id}
              onClick={() => {
                setActiveTab(id);
                setSearch("");
                setStatusFilter("all");
              }}
              className={`mb-1 w-full rounded-lg px-3 py-3 text-left text-sm font-semibold transition ${
                activeTab === id
                  ? "bg-blue-600 text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {label}
            </button>
          ))}
        </aside>

        <main className="min-w-0">
          {error && (
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              <span>{error}</span>
              <button
                onClick={loadDashboard}
                className="font-bold underline"
              >
                Retry
              </button>
            </div>
          )}

          {loading ? (
            <div className="rounded-2xl bg-white p-12 text-center text-slate-500 shadow-sm">
              Loading dashboard data...
            </div>
          ) : (
            <>
              {activeTab === "overview" && (
                <>
                  <div className="mb-6">
                    <h2 className="text-xl font-bold">Dashboard Overview</h2>
                    <p className="mt-1 text-sm text-slate-500">
                      Live records retrieved from your backend.
                    </p>
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                    <StatCard
                      title="Total Complaints"
                      value={complaints.length}
                      description="All registered complaints"
                    />
                    <StatCard
                      title="Open Complaints"
                      value={openComplaints}
                      description="Awaiting action"
                    />
                    <StatCard
                      title="In Progress"
                      value={activeComplaints}
                      description="Currently being handled"
                    />
                    <StatCard
                      title="Resolved / Closed"
                      value={resolvedComplaints}
                      description="Completed complaint cases"
                    />
                    <StatCard
                      title="Service Requests"
                      value={services.length}
                      description="All service requests"
                    />
                    <StatCard
                      title="Pending Services"
                      value={pendingServices}
                      description="Awaiting confirmation"
                    />
                    <StatCard
                      title="Test Drive Requests"
                      value={testDrives.length}
                      description="All test drive requests"
                    />
                    <StatCard
                      title="Pending Test Drives"
                      value={pendingTestDrives}
                      description="Awaiting showroom confirmation"
                    />
                  </div>

                  <div className="mt-6 rounded-2xl bg-white p-5 shadow-sm">
                    <h3 className="mb-4 font-bold">Recent Complaints</h3>

                    <DataTable
                      columns={complaintColumns}
                      rows={[...complaints]
                        .sort((a, b) => b.id - a.id)
                        .slice(0, 5)}
                      emptyMessage="No complaints found."
                      onSelect={(row) =>
                        setSelectedRecord({
                          type: "complaint",
                          data: row,
                        })
                      }
                    />
                  </div>
                </>
              )}

              {activeTab !== "overview" && (
                <>
                  <div className="mb-5">
                    <h2 className="text-xl font-bold">
                      {navigation.find(([id]) => id === activeTab)?.[1]}
                    </h2>
                    <p className="mt-1 text-sm text-slate-500">
                      Search records, filter by status and view details.
                    </p>
                  </div>

                  <div className="mb-4 flex flex-col gap-3 sm:flex-row">
                    <input
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="Search by ID, customer, phone or vehicle..."
                      className="min-w-0 flex-1 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm outline-none focus:border-blue-500"
                    />

                    <select
                      value={statusFilter}
                      onChange={(event) =>
                        setStatusFilter(event.target.value)
                      }
                      className="rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm"
                    >
                      <option value="all">All statuses</option>

                      {(activeTab === "complaints"
                        ? STATUS_OPTIONS.complaints
                        : activeTab === "services"
                          ? STATUS_OPTIONS.services
                          : STATUS_OPTIONS.testDrives
                      ).map((status) => (
                        <option key={status} value={status}>
                          {status.replaceAll("_", " ")}
                        </option>
                      ))}
                    </select>
                  </div>

                  {activeTab === "complaints" && (
                    <DataTable
                      columns={complaintColumns}
                      rows={filteredComplaints}
                      emptyMessage="No matching complaints."
                      onSelect={(row) =>
                        setSelectedRecord({
                          type: "complaint",
                          data: row,
                        })
                      }
                    />
                  )}

                  {activeTab === "services" && (
                    <DataTable
                      columns={serviceColumns}
                      rows={filteredServices}
                      emptyMessage="No matching service requests."
                      onSelect={(row) =>
                        setSelectedRecord({
                          type: "service",
                          data: row,
                        })
                      }
                    />
                  )}

                  {activeTab === "test-drives" && (
                    <DataTable
                      columns={testDriveColumns}
                      rows={filteredTestDrives}
                      emptyMessage="No matching test-drive requests."
                      onSelect={(row) =>
                        setSelectedRecord({
                          type: "test-drive",
                          data: row,
                        })
                      }
                    />
                  )}
                </>
              )}
            </>
          )}
        </main>
      </div>

      {selectedRecord && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
          onClick={() => setSelectedRecord(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="mb-5 flex items-center justify-between">
              <h2 className="text-xl font-bold">
                {selectedRecord.type.replace("-", " ")} #
                {selectedRecord.data.id}
              </h2>

              <button
                onClick={() => setSelectedRecord(null)}
                className="rounded-lg px-3 py-1 text-xl text-slate-500 hover:bg-slate-100"
              >
                ×
              </button>
            </div>

            <div className="space-y-3">
              {Object.entries(selectedRecord.data).map(([key, value]) => (
                <div
                  key={key}
                  className="border-b border-slate-100 pb-3"
                >
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                    {key.replaceAll("_", " ")}
                  </p>

                  <p className="mt-1 break-words text-sm text-slate-800">
                    {value === null || value === undefined
                      ? "—"
                      : String(value)}
                  </p>
                </div>
              ))}
            </div>

            <div className="mt-6 border-t border-slate-200 pt-5">
              <label className="mb-2 block text-sm font-semibold text-slate-700">
                Update Status
              </label>

              <select
                value={selectedRecord.data.status}
                disabled={
                  updating ===
                  `${selectedRecord.type}-${selectedRecord.data.id}`
                }
                onChange={(event) =>
                  updateStatus(
                    selectedRecord.type,
                    selectedRecord.data,
                    event.target.value
                  )
                }
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm disabled:opacity-50"
              >
                {(selectedRecord.type === "complaint"
                  ? STATUS_OPTIONS.complaints
                  : selectedRecord.type === "service"
                    ? STATUS_OPTIONS.services
                    : STATUS_OPTIONS.testDrives
                ).map((status) => (
                  <option key={status} value={status}>
                    {status.replaceAll("_", " ")}
                  </option>
                ))}
              </select>

              {updating ===
                `${selectedRecord.type}-${selectedRecord.data.id}` && (
                <p className="mt-2 text-sm text-blue-600">
                  Updating status...
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
