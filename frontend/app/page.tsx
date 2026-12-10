"use client";

import React, { useState, useEffect, useCallback } from "react";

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

export default function Dashboard() {
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [selectedDoc, setSelectedDoc] = useState<DocItem | null>(null);
  const [rawText, setRawText] = useState<string>("");
  const [editForm, setEditForm] = useState<ExtractedData | null>(null);

  const [query, setQuery] = useState("");
  const [searchMode, setSearchMode] = useState("hybrid");
  const [statusFilter, setStatusFilter] = useState("");
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);

  const fetchDocsAndStats = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      if (query.trim()) params.append("q", query.trim());
      if (statusFilter) params.append("status", statusFilter);
      params.append("mode", searchMode);

      const [docsRes, statsRes] = await Promise.all([
        fetch(${API_BASE}/documents?),
        fetch(${API_BASE}/stats),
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

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files || e.target.files.length === 0) return;
    setUploading(true);
    const formData = new FormData();
    Array.from(e.target.files).forEach((file) => formData.append("files", file));

    try {
      await fetch(${API_BASE}/documents/upload, {
        method: "POST",
        body: formData,
      });
      await fetchDocsAndStats();
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const openDocument = async (doc: DocItem) => {
    setSelectedDoc(doc);
    setEditForm(
      doc.extracted_data || {
        invoice_number: "",
        invoice_date: "",
        supplier_name: "",
        customer_name: "",
        subtotal: null,
        tax: null,
        total: null,
        currency: "USD",
        line_items: [],
        uncertain_fields: [],
      }
    );
    try {
      const res = await fetch(${API_BASE}/documents/);
      if (res.ok) {
        const data = await res.json();
        setRawText(data.raw_text || "");
      }
    } catch {
      setRawText("");
    }
  };

  const handleSaveCorrection = async () => {
    if (!selectedDoc || !editForm) return;
    setSaving(true);
    try {
      const res = await fetch(${API_BASE}/documents//correct, {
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
    await fetch(${API_BASE}/documents//reprocess, { method: "POST" });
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
        {/* Header & Multi-File Upload */}
        <div className="flex flex-col md:flex-row md:items-center md:justify-between bg-white p-6 rounded-xl shadow-sm border border-slate-200 gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              AI Document Intelligence System
            </h1>
            <p className="text-sm text-slate-500">
              Automated OCR, Structured Invoice Extraction, Math & Cross-Verification
            </p>
          </div>
          <label className="cursor-pointer bg-indigo-600 hover:bg-indigo-700 text-white font-medium px-5 py-2.5 rounded-lg shadow-sm transition inline-flex items-center gap-2">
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

        {/* Metrics Bar */}
        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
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
              <div className="text-xs text-rose-600 uppercase">Failed</div>
              <div className="text-2xl font-bold text-rose-700">{stats.failed}</div>
            </div>
            <div className="bg-white p-4 rounded-xl border border-slate-200">
              <div className="text-xs text-slate-500 uppercase">Avg Speed</div>
              <div className="text-2xl font-bold">{stats.avg_processing_time_sec}s</div>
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

        {/* Main Content Split: Document List + Inspector */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Document List */}
          <div className="lg:col-span-6 bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 font-semibold text-sm bg-slate-100">
              Processed Documents ({docs.length})
            </div>
            <div className="divide-y divide-slate-200 max-h-[620px] overflow-y-auto">
              {docs.length === 0 && (
                <div className="p-8 text-center text-slate-400 text-sm">
                  No documents found. Upload PDFs, images, Excel, or CSV files to begin.
                </div>
              )}
              {docs.map((doc) => (
                <div
                  key={doc.id}
                  onClick={() => openDocument(doc)}
                  className={p-4 cursor-pointer hover:bg-indigo-50/50 transition }
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-sm truncate">{doc.filename}</span>
                    <span className={	ext-xs px-2.5 py-0.5 rounded-full border font-medium }>
                      {doc.status}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-xs text-slate-500">
                    <span>
                      {doc.file_type.toUpperCase()} • {doc.page_count} pg •{" "}
                      {doc.extracted_data?.invoice_number || "No Inv#"}
                    </span>
                    <span>
                      {doc.extracted_data?.total != null
                        ? ${doc.extracted_data.currency || ""} 
                        : ""}
                    </span>
                  </div>
                  {doc.validation_errors?.length > 0 && (
                    <div className="mt-2 text-xs text-amber-700 bg-amber-50 px-2 py-1 rounded">
                      ⚠ {doc.validation_errors.length} validation flag(s)
                    </div>
                  )}
                  {doc.status === "FAILED" && (
                    <div className="mt-2 flex items-center justify-between text-xs text-rose-700 bg-rose-50 px-2 py-1 rounded">
                      <span className="truncate">{doc.error_message}</span>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleReprocess(doc.id);
                        }}
                        className="ml-2 underline font-semibold shrink-0"
                      >
                        Retry
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Detail & Manual Correction Panel */}
          <div className="lg:col-span-6 bg-white rounded-xl border border-slate-200 p-5 space-y-4">
            {!selectedDoc || !editForm ? (
              <div className="h-96 flex items-center justify-center text-slate-400 text-sm">
                Select a document from the left to inspect extracted fields and validation flags.
              </div>
            ) : (
              <>
                <div className="flex items-center justify-between border-b pb-3">
                  <div>
                    <h2 className="font-bold text-base">{selectedDoc.filename}</h2>
                    <span className="text-xs text-slate-500">
                      Processed in {selectedDoc.processing_time_sec ?? "-"}s
                    </span>
                  </div>
                  <button
                    onClick={() => handleReprocess(selectedDoc.id)}
                    className="text-xs bg-slate-100 hover:bg-slate-200 px-3 py-1.5 rounded-lg font-medium"
                  >
                    Reprocess
                  </button>
                </div>

                {/* Validation Alerts */}
                {selectedDoc.validation_errors?.length > 0 && (
                  <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 space-y-1">
                    <div className="text-xs font-bold text-amber-900 uppercase">
                      Validation Flags (Manual Review Required)
                    </div>
                    {selectedDoc.validation_errors.map((err, i) => (
                      <div key={i} className="text-xs text-amber-800">
                        • <strong>[{err.code}]</strong> {err.message}
                      </div>
                    ))}
                  </div>
                )}

                {/* Editable Structured Fields */}
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <label className="block text-xs text-slate-500 mb-1">Invoice Number</label>
                    <input
                      type="text"
                      value={editForm.invoice_number || ""}
                      onChange={(e) => setEditForm({ ...editForm, invoice_number: e.target.value || null })}
                      className="w-full border rounded-lg px-3 py-1.5"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-500 mb-1">Invoice Date</label>
                    <input
                      type="text"
                      value={editForm.invoice_date || ""}
                      onChange={(e) => setEditForm({ ...editForm, invoice_date: e.target.value || null })}
                      className="w-full border rounded-lg px-3 py-1.5"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-500 mb-1">Supplier Name</label>
                    <input
                      type="text"
                      value={editForm.supplier_name || ""}
                      onChange={(e) => setEditForm({ ...editForm, supplier_name: e.target.value || null })}
                      className="w-full border rounded-lg px-3 py-1.5"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-500 mb-1">Customer Name</label>
                    <input
                      type="text"
                      value={editForm.customer_name || ""}
                      onChange={(e) => setEditForm({ ...editForm, customer_name: e.target.value || null })}
                      className="w-full border rounded-lg px-3 py-1.5"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-500 mb-1">Subtotal</label>
                    <input
                      type="number"
                      step="0.01"
                      value={editForm.subtotal ?? ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, subtotal: e.target.value ? parseFloat(e.target.value) : null })
                      }
                      className="w-full border rounded-lg px-3 py-1.5"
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
                      className="w-full border rounded-lg px-3 py-1.5"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-500 mb-1">Total</label>
                    <input
                      type="number"
                      step="0.01"
                      value={editForm.total ?? ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, total: e.target.value ? parseFloat(e.target.value) : null })
                      }
                      className="w-full border rounded-lg px-3 py-1.5 font-semibold"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-500 mb-1">Currency</label>
                    <input
                      type="text"
                      value={editForm.currency || ""}
                      onChange={(e) => setEditForm({ ...editForm, currency: e.target.value || null })}
                      className="w-full border rounded-lg px-3 py-1.5"
                    />
                  </div>
                </div>

                <button
                  onClick={handleSaveCorrection}
                  disabled={saving}
                  className="w-full bg-emerald-600 hover:bg-emerald-700 text-white font-medium py-2 rounded-lg text-sm transition"
                >
                  {saving ? "Saving & Re-validating..." : "Save Corrections & Mark Verified"}
                </button>

                {/* Raw OCR / Extracted Text Preview */}
                <div>
                  <div className="text-xs font-semibold text-slate-500 mb-1">Extracted Raw Text</div>
                  <pre className="bg-slate-900 text-slate-100 text-xs p-3 rounded-lg max-h-40 overflow-y-auto whitespace-pre-wrap">
                    {rawText || "No raw text available."}
                  </pre>
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}