"use client";

import React, { useState, useEffect, useCallback, useMemo } from "react";

const API_BASE = "http://127.0.0.1:8000/api";

interface ValidationError {
  code: string;
  field?: string;
  severity: string;
  message: string;
}

interface LineItem {
  description?: string | null;
  quantity?: number | null;
  unit_price?: number | null;
  amount?: number | null;
}

interface ExtractedData {
  document_type?: string | null;
  invoice_number?: string | null;
  invoice_date?: string | null;
  supplier_name?: string | null;
  customer_name?: string | null;
  subtotal?: number | null;
  tax?: number | null;
  total?: number | null;
  currency?: string | null;
  line_items?: LineItem[];
  uncertain_fields?: string[];
}

interface DocItem {
  id: string;
  filename: string;
  file_type: string;
  page_count: number;
  status: string;
  extracted_data: ExtractedData | null;
  validation_errors: ValidationError[];
  needs_review: boolean;
  processing_time_sec: number | null;
  error_message: string | null;
  created_at: string;
}

interface Stats {
  total_documents: number;
  completed: number;
  needs_review: number;
  failed: number;
  processing: number;
  success_rate_pct: number;
  avg_processing_time_sec: number;
}

interface Citation {
  id: string;
  filename: string;
  invoice_number?: string | null;
  total?: number | null;
  status: string;
}

export default function Dashboard() {
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [selectedDoc, setSelectedDoc] = useState<DocItem | null>(null);
  const [rawText, setRawText] = useState<string>("");
  const [editForm, setEditForm] = useState<ExtractedData | null>(null);
  const [activeTab, setActiveTab] = useState<"editor" | "preview" | "raw">("editor");

  const [query, setQuery] = useState("");
  const [searchMode, setSearchMode] = useState("hybrid");
  const [statusFilter, setStatusFilter] = useState("");
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);

  // Panels
  const [chatOpen, setChatOpen] = useState(false);
  const [analyticsOpen, setAnalyticsOpen] = useState(true);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatAnswer, setChatAnswer] = useState<string | null>(null);
  const [chatCitations, setChatCitations] = useState<Citation[]>([]);

  const fetchDocsAndStats = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      if (query.trim()) params.append("q", query.trim());
      if (statusFilter) params.append("status", statusFilter);
      params.append("mode", searchMode);

      const [docsRes, statsRes] = await Promise.all([
        fetch(`${API_BASE}/documents?${params.toString()}`),
        fetch(`${API_BASE}/stats`),
      ]);
      if (docsRes.ok) setDocs(await docsRes.json());
      if (statsRes.ok) setStats(await statsRes.json());
    } catch (err) {
      console.error("API fetch error:", err);
    }
  }, [query, statusFilter, searchMode]);

  useEffect(() => {
    fetchDocsAndStats();
    const interval = setInterval(fetchDocsAndStats, 3000);
    return () => clearInterval(interval);
  }, [fetchDocsAndStats]);

  // Financial Analytics Calculations
  const analytics = useMemo(() => {
    const supplierMap: Record<string, number> = {};
    let grandTotal = 0;
    let fraudAlerts = 0;

    docs.forEach((d) => {
      const tot = d.extracted_data?.total;
      const sup = d.extracted_data?.supplier_name || "Unknown / Unassigned Supplier";
      if (typeof tot === "number" && !isNaN(tot)) {
        grandTotal += tot;
        supplierMap[sup] = (supplierMap[sup] || 0) + tot;
      }
      if (d.validation_errors?.some((e) => e.code.includes("DUPLICATE") || e.code.includes("ANOMALY") || e.code.includes("MISMATCH"))) {
        fraudAlerts += 1;
      }
    });

    const suppliers = Object.entries(supplierMap)
      .map(([name, amount]) => ({ name, amount }))
      .sort((a, b) => b.amount - a.amount)
      .slice(0, 5);

    return { grandTotal, suppliers, fraudAlerts };
  }, [docs]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files || e.target.files.length === 0) return;
    setUploading(true);
    const formData = new FormData();
    Array.from(e.target.files).forEach((file) => formData.append("files", file));

    try {
      await fetch(`${API_BASE}/documents/upload`, {
        method: "POST",
        body: formData,
      });
      await fetchDocsAndStats();
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleAskAI = async (customPrompt?: string) => {
    const q = (customPrompt ?? chatInput).trim();
    if (!q) return;
    setChatInput(q);
    setChatLoading(true);
    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: q }),
      });
      if (res.ok) {
        const data = await res.json();
        setChatAnswer(data.answer);
        setChatCitations(data.citations || []);
      }
    } finally {
      setChatLoading(false);
    }
  };

  const openDocument = async (doc: DocItem) => {
    setSelectedDoc(doc);
    setEditForm({
      invoice_number: doc.extracted_data?.invoice_number || "",
      invoice_date: doc.extracted_data?.invoice_date || "",
      supplier_name: doc.extracted_data?.supplier_name || "",
      customer_name: doc.extracted_data?.customer_name || "",
      subtotal: doc.extracted_data?.subtotal ?? null,
      tax: doc.extracted_data?.tax ?? null,
      total: doc.extracted_data?.total ?? null,
      currency: doc.extracted_data?.currency || "USD",
      line_items: doc.extracted_data?.line_items ? [...doc.extracted_data.line_items] : [],
      uncertain_fields: doc.extracted_data?.uncertain_fields || [],
    });
    try {
      const res = await fetch(`${API_BASE}/documents/${doc.id}`);
      if (res.ok) {
        const data = await res.json();
        setRawText(data.raw_text || "");
      }
    } catch {
      setRawText("");
    }
  };

  const updateLineItem = (idx: number, field: keyof LineItem, val: string) => {
    if (!editForm) return;
    const items = [...(editForm.line_items || [])];
    const current = { ...items[idx] };
    if (field === "description") {
      current.description = val;
    } else {
      const num = val === "" ? null : parseFloat(val);
      current[field] = num;
      if ((field === "quantity" || field === "unit_price") && current.quantity != null && current.unit_price != null) {
        current.amount = Number((current.quantity * current.unit_price).toFixed(2));
      }
    }
    items[idx] = current;
    setEditForm({ ...editForm, line_items: items });
  };

  const addLineItem = () => {
    if (!editForm) return;
    setEditForm({
      ...editForm,
      line_items: [...(editForm.line_items || []), { description: "", quantity: 1, unit_price: 0, amount: 0 }],
    });
  };

  const removeLineItem = (idx: number) => {
    if (!editForm) return;
    const items = (editForm.line_items || []).filter((_, i) => i !== idx);
    setEditForm({ ...editForm, line_items: items });
  };

  const autoCalculateTotals = () => {
    if (!editForm) return;
    const items = editForm.line_items || [];
    const sub = items.length > 0
      ? Number(items.reduce((acc, it) => acc + (it.amount || 0), 0).toFixed(2))
      : (editForm.subtotal || 0);
    const taxVal = editForm.tax || 0;
    setEditForm({
      ...editForm,
      subtotal: sub,
      total: Number((sub + taxVal).toFixed(2)),
    });
  };

  const handleSaveCorrection = async () => {
    if (!selectedDoc || !editForm) return;
    setSaving(true);
    try {
      const res = await fetch(`${API_BASE}/documents/${selectedDoc.id}/correct`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ extracted_data: editForm, resolved: true }),
      });
      if (res.ok) {
        const updated = await res.json();
        setSelectedDoc(updated);
        await fetchDocsAndStats();
      }
    } finally {
      setSaving(false);
    }
  };

  const handleReprocess = async (id: string) => {
    await fetch(`${API_BASE}/documents/${id}/reprocess`, { method: "POST" });
    await fetchDocsAndStats();
  };

  const badgeColor = (status: string) => {
    switch (status) {
      case "COMPLETED":
        return "bg-emerald-100 text-emerald-800 border-emerald-300";
      case "NEEDS_REVIEW":
        return "bg-amber-100 text-amber-800 border-amber-300";
      case "FAILED":
        return "bg-rose-100 text-rose-800 border-rose-300";
      default:
        return "bg-sky-100 text-sky-800 border-sky-300";
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 p-6">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex flex-col md:flex-row md:items-center md:justify-between bg-white p-6 rounded-xl shadow-sm border border-slate-200 gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              AI Document Intelligence System
            </h1>
            <p className="text-sm text-slate-500">
              Visual Preview, Line-Item Editor, Fraud Guard, RAG Q&amp;A &amp; Analytics
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              onClick={() => setAnalyticsOpen(!analyticsOpen)}
              className="bg-slate-100 hover:bg-slate-200 text-slate-800 font-medium px-3.5 py-2.5 rounded-lg text-sm transition"
            >
              {analyticsOpen ? "Hide Analytics" : "Show Analytics"}
            </button>
            <button
              onClick={() => setChatOpen(!chatOpen)}
              className="bg-slate-900 hover:bg-slate-800 text-white font-medium px-4 py-2.5 rounded-lg text-sm shadow-sm transition"
            >
              {chatOpen ? "Hide AI Assistant" : "Ask AI Assistant"}
            </button>
            <a
              href={`${API_BASE}/documents/export/excel`}
              className="bg-emerald-600 hover:bg-emerald-700 text-white font-medium px-4 py-2.5 rounded-lg text-sm shadow-sm transition"
            >
              Export Excel (.xlsx)
            </a>
            <label className="cursor-pointer bg-indigo-600 hover:bg-indigo-700 text-white font-medium px-5 py-2.5 rounded-lg text-sm shadow-sm transition inline-flex items-center gap-2">
              <span>{uploading ? "Uploading..." : "+ Upload Documents"}</span>
              <input
                type="file"
                multiple
                accept=".pdf,.jpg,.jpeg,.png,.tiff,.tif,.xlsx,.xls,.csv"
                onChange={handleUpload}
                className="hidden"
                disabled={uploading}
              />
            </label>
          </div>
        </div>

        {/* Collapsible RAG Chat Assistant */}
        {chatOpen && (
          <div className="bg-slate-900 text-white p-5 rounded-xl shadow-md space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-bold text-base">Chat with Your Documents (RAG + Citations)</h2>
                <p className="text-xs text-slate-400">
                  Ask natural language questions across all uploaded invoices, ledgers, and OCR scans.
                </p>
              </div>
              <div className="flex flex-wrap gap-2 text-xs">
                <button
                  onClick={() => handleAskAI("What is the total amount across all invoices?")}
                  className="bg-slate-800 hover:bg-slate-700 px-3 py-1 rounded-full border border-slate-700"
                >
                  Total invoice amount?
                </button>
                <button
                  onClick={() => handleAskAI("Which documents have validation errors?")}
                  className="bg-slate-800 hover:bg-slate-700 px-3 py-1 rounded-full border border-slate-700"
                >
                  Show validation &amp; fraud alerts
                </button>
              </div>
            </div>

            <div className="flex gap-2">
              <input
                type="text"
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleAskAI()}
                placeholder="Ask e.g. 'Summarize invoices from Apex Global' or 'Which documents need review?'"
                className="flex-1 bg-slate-800 border border-slate-700 rounded-lg px-4 py-2 text-sm text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <button
                onClick={() => handleAskAI()}
                disabled={chatLoading}
                className="bg-indigo-600 hover:bg-indigo-500 px-5 py-2 rounded-lg text-sm font-medium"
              >
                {chatLoading ? "Thinking..." : "Ask AI"}
              </button>
            </div>

            {chatAnswer && (
              <div className="bg-slate-800/80 border border-slate-700 rounded-lg p-4 space-y-3">
                <p className="text-sm text-slate-100 leading-relaxed whitespace-pre-wrap">{chatAnswer}</p>
                {chatCitations.length > 0 && (
                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-700">
                    <span className="text-xs text-slate-400">Sources:</span>
                    {chatCitations.map((c) => (
                      <button
                        key={c.id}
                        onClick={() => {
                          const found = docs.find((d) => d.id === c.id);
                          if (found) openDocument(found);
                        }}
                        className="text-xs bg-slate-700 hover:bg-indigo-600 px-2.5 py-1 rounded text-slate-200 transition"
                      >
                        {c.filename} ({c.invoice_number || "No Inv#"})
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* Metrics Bar */}
        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-6 gap-4">
            <div className="bg-white p-4 rounded-xl border border-slate-200">
              <div className="text-xs text-slate-500 uppercase">Total Docs</div>
              <div className="text-2xl font-bold">{stats.total_documents}</div>
            </div>
            <div className="bg-white p-4 rounded-xl border border-slate-200">
              <div className="text-xs text-emerald-600 uppercase">Verified</div>
              <div className="text-2xl font-bold text-emerald-700">{stats.completed}</div>
            </div>
            <div className="bg-white p-4 rounded-xl border border-slate-200">
              <div className="text-xs text-amber-600 uppercase">Needs Review</div>
              <div className="text-2xl font-bold text-amber-700">{stats.needs_review}</div>
            </div>
            <div className="bg-white p-4 rounded-xl border border-slate-200">
              <div className="text-xs text-rose-600 uppercase">Fraud / Mismatch</div>
              <div className="text-2xl font-bold text-rose-700">{analytics.fraudAlerts}</div>
            </div>
            <div className="bg-white p-4 rounded-xl border border-slate-200">
              <div className="text-xs text-indigo-600 uppercase">Total Value</div>
              <div className="text-2xl font-bold text-indigo-700">${analytics.grandTotal.toFixed(2)}</div>
            </div>
            <div className="bg-white p-4 rounded-xl border border-slate-200">
              <div className="text-xs text-slate-500 uppercase">Avg Speed</div>
              <div className="text-2xl font-bold">{stats.avg_processing_time_sec}s</div>
            </div>
          </div>
        )}

        {/* Financial Analytics & Spend Breakdown */}
        {analyticsOpen && docs.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-800 uppercase">Top Suppliers by Spend</h3>
                <span className="text-xs text-slate-500">Total: ${analytics.grandTotal.toFixed(2)}</span>
              </div>
              {analytics.suppliers.length === 0 ? (
                <p className="text-xs text-slate-400">No monetary totals extracted yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {analytics.suppliers.map((s) => {
                    const pct = analytics.grandTotal > 0 ? Math.round((s.amount / analytics.grandTotal) * 100) : 0;
                    return (
                      <div key={s.name} className="space-y-1">
                        <div className="flex justify-between text-xs font-medium">
                          <span className="truncate max-w-[240px]">{s.name}</span>
                          <span>${s.amount.toFixed(2)} ({pct}%)</span>
                        </div>
                        <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                          <div className="bg-indigo-600 h-full rounded-full" style={{ width: `${pct}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-800 uppercase">Audit &amp; Pipeline Health</h3>
                <span className="text-xs text-emerald-600 font-semibold">{stats?.success_rate_pct ?? 100}% Success</span>
              </div>
              <div className="space-y-2.5 text-xs">
                <div>
                  <div className="flex justify-between mb-1">
                    <span className="text-emerald-700 font-medium">Verified &amp; Clean</span>
                    <span>{stats?.completed ?? 0} docs</span>
                  </div>
                  <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                    <div
                      className="bg-emerald-500 h-full"
                      style={{ width: `${stats?.total_documents ? ((stats.completed / stats.total_documents) * 100) : 0}%` }}
                    />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between mb-1">
                    <span className="text-amber-700 font-medium">Flagged for Review (Math / Duplicate / Anomaly)</span>
                    <span>{stats?.needs_review ?? 0} docs</span>
                  </div>
                  <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                    <div
                      className="bg-amber-500 h-full"
                      style={{ width: `${stats?.total_documents ? ((stats.needs_review / stats.total_documents) * 100) : 0}%` }}
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Hybrid Search & Filter Controls */}
        <div className="bg-white p-4 rounded-xl border border-slate-200 flex flex-col md:flex-row gap-3">
          <input
            type="text"
            placeholder="Search invoice #, supplier, amount, or semantic concepts..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 border border-slate-300 rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
          <select
            value={searchMode}
            onChange={(e) => setSearchMode(e.target.value)}
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm bg-white"
          >
            <option value="hybrid">Hybrid Search</option>
            <option value="keyword">Keyword Only</option>
            <option value="semantic">Semantic Vector</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm bg-white"
          >
            <option value="">All Statuses</option>
            <option value="COMPLETED">Completed</option>
            <option value="NEEDS_REVIEW">Needs Review</option>
            <option value="PROCESSING">Processing</option>
            <option value="FAILED">Failed</option>
          </select>
        </div>

        {/* Main Content Split */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left: Document List */}
          <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 font-semibold text-sm bg-slate-100">
              Processed Documents ({docs.length})
            </div>
            <div className="divide-y divide-slate-200 max-h-[700px] overflow-y-auto">
              {docs.length === 0 && (
                <div className="p-8 text-center text-slate-400 text-sm">
                  No documents found. Upload PDFs, images, Excel, or CSV files to begin.
                </div>
              )}
              {docs.map((doc) => (
                <div
                  key={doc.id}
                  onClick={() => openDocument(doc)}
                  className={`p-4 cursor-pointer hover:bg-indigo-50/50 transition ${
                    selectedDoc?.id === doc.id ? "bg-indigo-50 border-l-4 border-indigo-600" : ""
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-sm truncate">{doc.filename}</span>
                    <span className={`text-xs px-2.5 py-0.5 rounded-full border font-medium ${badgeColor(doc.status)}`}>
                      {doc.status}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-xs text-slate-500">
                    <span>
                      <span className="font-semibold text-indigo-600">{doc.extracted_data?.document_type || "INVOICE"}</span> • {doc.file_type.toUpperCase()} • {doc.page_count} pg •{" "}
                      {doc.extracted_data?.invoice_number || "No Inv#"}
                    </span>
                    <span className="font-medium text-slate-700">
                      {doc.extracted_data?.total != null
                        ? `${doc.extracted_data.currency || ""} ${doc.extracted_data.total}`
                        : ""}
                    </span>
                  </div>
                  {doc.validation_errors?.length > 0 && (
                    <div className="mt-2 text-xs text-amber-700 bg-amber-50 px-2 py-1 rounded">
                      ⚠ {doc.validation_errors.length} validation/fraud flag(s)
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Right: Inspector */}
          <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-5 space-y-4">
            {!selectedDoc || !editForm ? (
              <div className="h-96 flex items-center justify-center text-slate-400 text-sm">
                Select a document from the left to preview file and edit extracted line items.
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between border-b pb-3 gap-2">
                  <div>
                    <h2 className="font-bold text-base">{selectedDoc.filename}</h2>
                    <span className="text-xs text-slate-500">
                      Processed in {selectedDoc.processing_time_sec ?? "-"}s
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="inline-flex rounded-lg bg-slate-100 p-1 text-xs font-medium">
                      <button
                        onClick={() => setActiveTab("editor")}
                        className={`px-3 py-1 rounded-md transition ${activeTab === "editor" ? "bg-white shadow text-indigo-600" : "text-slate-600"}`}
                      >
                        Fields &amp; Line Items
                      </button>
                      <button
                        onClick={() => setActiveTab("preview")}
                        className={`px-3 py-1 rounded-md transition ${activeTab === "preview" ? "bg-white shadow text-indigo-600" : "text-slate-600"}`}
                      >
                        Visual Preview
                      </button>
                      <button
                        onClick={() => setActiveTab("raw")}
                        className={`px-3 py-1 rounded-md transition ${activeTab === "raw" ? "bg-white shadow text-indigo-600" : "text-slate-600"}`}
                      >
                        Raw OCR
                      </button>
                    </div>
                    <button
                      onClick={() => handleReprocess(selectedDoc.id)}
                      className="text-xs bg-slate-100 hover:bg-slate-200 px-3 py-1.5 rounded-lg font-medium"
                    >
                      Reprocess
                    </button>
                  </div>
                </div>

                {selectedDoc.validation_errors?.length > 0 && (
                  <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 space-y-1">
                    <div className="text-xs font-bold text-amber-900 uppercase">
                      Validation &amp; Fraud Guard Alerts
                    </div>
                    {selectedDoc.validation_errors.map((err, i) => (
                      <div key={i} className="text-xs text-amber-800">
                        • <strong>[{err.code}]</strong> {err.message}
                      </div>
                    ))}
                  </div>
                )}

                {activeTab === "editor" && (
                  <div className="space-y-4">
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
                      <div>
                        <label className="block text-xs text-slate-500 mb-1">Invoice #</label>
                        <input
                          type="text"
                          value={editForm.invoice_number || ""}
                          onChange={(e) => setEditForm({ ...editForm, invoice_number: e.target.value || null })}
                          className="w-full border rounded-lg px-2.5 py-1.5"
                        />
                      </div>
                      <div>
                        <label className="block text-xs text-slate-500 mb-1">Date</label>
                        <input
                          type="text"
                          value={editForm.invoice_date || ""}
                          onChange={(e) => setEditForm({ ...editForm, invoice_date: e.target.value || null })}
                          className="w-full border rounded-lg px-2.5 py-1.5"
                        />
                      </div>
                      <div>
                        <label className="block text-xs text-slate-500 mb-1">Supplier</label>
                        <input
                          type="text"
                          value={editForm.supplier_name || ""}
                          onChange={(e) => setEditForm({ ...editForm, supplier_name: e.target.value || null })}
                          className="w-full border rounded-lg px-2.5 py-1.5"
                        />
                      </div>
                      <div>
                        <label className="block text-xs text-slate-500 mb-1">Customer</label>
                        <input
                          type="text"
                          value={editForm.customer_name || ""}
                          onChange={(e) => setEditForm({ ...editForm, customer_name: e.target.value || null })}
                          className="w-full border rounded-lg px-2.5 py-1.5"
                        />
                      </div>
                    </div>

                    <div className="border border-slate-200 rounded-lg overflow-hidden">
                      <div className="bg-slate-100 px-3 py-2 flex items-center justify-between">
                        <span className="text-xs font-bold text-slate-700 uppercase">
                          Line Items ({editForm.line_items?.length || 0})
                        </span>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={autoCalculateTotals}
                            className="text-xs bg-indigo-100 text-indigo-700 hover:bg-indigo-200 px-2.5 py-1 rounded font-medium"
                          >
                            Auto-Calc Totals
                          </button>
                          <button
                            type="button"
                            onClick={addLineItem}
                            className="text-xs bg-slate-800 text-white hover:bg-slate-700 px-2.5 py-1 rounded font-medium"
                          >
                            + Add Item
                          </button>
                        </div>
                      </div>
                      <div className="overflow-x-auto">
                        <table className="w-full text-xs text-left">
                          <thead className="bg-slate-50 text-slate-500 border-b">
                            <tr>
                              <th className="px-3 py-2">Description</th>
                              <th className="px-2 py-2 w-16">Qty</th>
                              <th className="px-2 py-2 w-24">Unit Price</th>
                              <th className="px-2 py-2 w-24">Amount</th>
                              <th className="px-2 py-2 w-10"></th>
                            </tr>
                          </thead>
                          <tbody className="divide-y">
                            {(!editForm.line_items || editForm.line_items.length === 0) && (
                              <tr>
                                <td colSpan={5} className="px-3 py-4 text-center text-slate-400">
                                  No line items extracted. Click &quot;+ Add Item&quot; to insert rows manually.
                                </td>
                              </tr>
                            )}
                            {editForm.line_items?.map((item, idx) => (
                              <tr key={idx}>
                                <td className="p-1.5">
                                  <input
                                    type="text"
                                    value={item.description || ""}
                                    onChange={(e) => updateLineItem(idx, "description", e.target.value)}
                                    placeholder="Item name"
                                    className="w-full border rounded px-2 py-1"
                                  />
                                </td>
                                <td className="p-1.5">
                                  <input
                                    type="number"
                                    value={item.quantity ?? ""}
                                    onChange={(e) => updateLineItem(idx, "quantity", e.target.value)}
                                    className="w-full border rounded px-2 py-1"
                                  />
                                </td>
                                <td className="p-1.5">
                                  <input
                                    type="number"
                                    step="0.01"
                                    value={item.unit_price ?? ""}
                                    onChange={(e) => updateLineItem(idx, "unit_price", e.target.value)}
                                    className="w-full border rounded px-2 py-1"
                                  />
                                </td>
                                <td className="p-1.5">
                                  <input
                                    type="number"
                                    step="0.01"
                                    value={item.amount ?? ""}
                                    onChange={(e) => updateLineItem(idx, "amount", e.target.value)}
                                    className="w-full border rounded px-2 py-1 font-medium"
                                  />
                                </td>
                                <td className="p-1.5 text-center">
                                  <button
                                    type="button"
                                    onClick={() => removeLineItem(idx)}
                                    className="text-rose-600 hover:text-rose-800 font-bold"
                                  >
                                    ✕
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm bg-slate-50 p-3 rounded-lg border">
                      <div>
                        <label className="block text-xs text-slate-500 mb-1">Subtotal</label>
                        <input
                          type="number"
                          step="0.01"
                          value={editForm.subtotal ?? ""}
                          onChange={(e) =>
                            setEditForm({ ...editForm, subtotal: e.target.value ? parseFloat(e.target.value) : null })
                          }
                          className="w-full border rounded-lg px-2.5 py-1.5 bg-white"
                        />
                      </div>
                      <div>
                        <label className="block text-xs text-slate-500 mb-1">Tax</label>
                        <input
                          type="number"
                          step="0.01"
                          value={editForm.tax ?? ""}
                          onChange={(e) =>
                            setEditForm({ ...editForm, tax: e.target.value ? parseFloat(e.target.value) : null })
                          }
                          className="w-full border rounded-lg px-2.5 py-1.5 bg-white"
                        />
                      </div>
                      <div>
                        <label className="block text-xs text-slate-500 mb-1">Grand Total</label>
                        <input
                          type="number"
                          step="0.01"
                          value={editForm.total ?? ""}
                          onChange={(e) =>
                            setEditForm({ ...editForm, total: e.target.value ? parseFloat(e.target.value) : null })
                          }
                          className="w-full border rounded-lg px-2.5 py-1.5 font-bold bg-white"
                        />
                      </div>
                      <div>
                        <label className="block text-xs text-slate-500 mb-1">Currency</label>
                        <input
                          type="text"
                          value={editForm.currency || ""}
                          onChange={(e) => setEditForm({ ...editForm, currency: e.target.value || null })}
                          className="w-full border rounded-lg px-2.5 py-1.5 bg-white"
                        />
                      </div>
                    </div>

                    <button
                      onClick={handleSaveCorrection}
                      disabled={saving}
                      className="w-full bg-emerald-600 hover:bg-emerald-700 text-white font-medium py-2.5 rounded-lg text-sm transition"
                    >
                      {saving ? "Saving & Re-validating..." : "Save Corrections & Mark Verified"}
                    </button>
                  </div>
                )}

                {activeTab === "preview" && (
                  <div className="border rounded-lg overflow-hidden bg-slate-100 h-[500px] flex items-center justify-center">
                    {selectedDoc.file_type === "pdf" ? (
                      <iframe
                        src={`${API_BASE}/documents/${selectedDoc.id}/file`}
                        className="w-full h-full"
                        title="PDF Document Preview"
                      />
                    ) : selectedDoc.file_type === "image" ? (
                      <img
                        src={`${API_BASE}/documents/${selectedDoc.id}/file`}
                        alt={selectedDoc.filename}
                        className="max-h-full max-w-full object-contain"
                      />
                    ) : (
                      <div className="text-center p-6 space-y-3">
                        <p className="text-sm text-slate-600">
                          Spreadsheet preview is rendered in the Raw OCR / Tabular tab.
                        </p>
                        <a
                          href={`${API_BASE}/documents/${selectedDoc.id}/file`}
                          className="inline-block bg-indigo-600 text-white text-xs px-4 py-2 rounded-lg"
                        >
                          Download Original {selectedDoc.file_type.toUpperCase()}
                        </a>
                      </div>
                    )}
                  </div>
                )}

                {activeTab === "raw" && (
                  <pre className="bg-slate-900 text-slate-100 text-xs p-4 rounded-lg h-[500px] overflow-y-auto whitespace-pre-wrap">
                    {rawText || "No raw text available."}
                  </pre>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
