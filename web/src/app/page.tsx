"use client";

import React, { useEffect, useState } from "react";
import {
  apiUrl,
  DISPLAY_API_URL,
  executeWithServerWake,
  fetchRunLogs,
  fmtBytes,
  fmtElapsed,
  fmtPct,
  fmtSignedPct,
  fmtSignedVnd,
  fmtVnd,
  GITHUB_REPO_URL,
  LogEntry,
  parseMissingSchemaDetails,
  ReplayResponse,
  runAgentPipeline,
  runReplayBatch,
  RunResponse,
  uploadFiles,
  validateBuiltin,
  ValidationResponse,
  VERCEL_APP_URL,
} from "@/lib/api";
import { MarkdownView } from "@/components/MarkdownView";

type TabKey =
  | "overview"
  | "diagnose"
  | "charts"
  | "reports"
  | "replay"
  | "downloads"
  | "logs";

const GATE_LABELS: Record<string, string> = {
  G1: "G1: Kiểm tra Schema (12 cột)",
  G2: "G2: Đối soát & Trùng mâu thuẫn",
  G3: "G3: Bất biến nối bảng",
  G4: "G4: Khớp tổng phân rã ΔGP",
};

const STEP_LABELS: { key: string; label: string }[] = [
  { key: "data_prep", label: "1. Làm sạch & Đối soát (data_prep)" },
  { key: "eda", label: "2. Khám phá & Giả thuyết (eda)" },
  { key: "kpi", label: "3. Tính 6 KPI chuẩn (kpi)" },
  { key: "diagnose", label: "4. Chẩn đoán Q3→Q4 (diagnose)" },
];

function badgeClass(status: string): string {
  if (status === "PASS" || status === "SUCCESS" || status === "OK") {
    return "bg-emerald-100 text-emerald-800 border-emerald-200";
  }
  if (status === "NEEDS_HUMAN_REVIEW" || status === "WARNING_CONFLICTING_DUPLICATE") {
    return "bg-amber-100 text-amber-800 border-amber-200";
  }
  if (status === "FAIL" || status === "FAILED" || status.startsWith("FAILED")) {
    return "bg-rose-100 text-rose-800 border-rose-200";
  }
  return "bg-slate-100 text-slate-600 border-slate-200";
}

function statusVi(status: string): string {
  if (status === "PASS" || status === "SUCCESS" || status === "OK") return "Đạt";
  if (status === "NEEDS_HUMAN_REVIEW") return "Cần kiểm tra";
  if (status === "FAIL" || status === "FAILED" || status.startsWith("FAILED")) return "Dừng (Lỗi)";
  return "Chưa chạy";
}

export default function HomePage() {
  const [mode, setMode] = useState<"builtin" | "upload">("builtin");
  const [validation, setValidation] = useState<ValidationResponse | null>(null);
  const [validating, setValidating] = useState(false);

  const [sessionId, setSessionId] = useState<string | undefined>(undefined);
  const [uploadId, setUploadId] = useState<string | undefined>(undefined);

  const [running, setRunning] = useState(false);
  const [runData, setRunData] = useState<RunResponse | null>(null);
  const [runError, setRunError] = useState<string | null>(null);

  const [replaying, setReplaying] = useState(false);
  const [replayData, setReplayData] = useState<ReplayResponse | null>(null);
  const [replayError, setReplayError] = useState<string | null>(null);

  const [elapsedSec, setElapsedSec] = useState(0);
  const [wakeMessage, setWakeMessage] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<TabKey>("overview");
  const [reportDoc, setReportDoc] = useState<
    "insights" | "quality_report" | "eda_narrative" | "kpi_definitions" | "test_report"
  >("insights");

  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [loadingLogs, setLoadingLogs] = useState(false);
  const [includeProjectLog, setIncludeProjectLog] = useState(false);

  const isBusy = running || replaying;

  useEffect(() => {
    if (!isBusy) return;
    setElapsedSec(0);
    const startedAt = Date.now();
    const timer = window.setInterval(() => {
      setElapsedSec(Math.floor((Date.now() - startedAt) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [isBusy]);

  async function handleSelectBuiltin() {
    setMode("builtin");
    setValidating(true);
    setRunError(null);
    setWakeMessage(null);
    try {
      const v = await executeWithServerWake(() => validateBuiltin(), {
        onWaking: (attempt, max) =>
          setWakeMessage(
            `Đang đánh thức máy chủ... (thử /api/health lần ${attempt}/${max}, cách nhau 20 giây)`
          ),
        onRetrying: () => setWakeMessage("Máy chủ đã phản hồi, đang kiểm tra lại dữ liệu..."),
      });
      setValidation(v);
    } catch (err) {
      setRunError(err instanceof Error ? err.message : "Lỗi kiểm tra bộ dữ liệu sẵn có.");
    } finally {
      setValidating(false);
      setWakeMessage(null);
    }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    setMode("upload");
    setValidating(true);
    setRunError(null);
    setWakeMessage(null);
    try {
      const v = await executeWithServerWake(() => uploadFiles(files, uploadId), {
        onWaking: (attempt, max) =>
          setWakeMessage(
            `Đang đánh thức máy chủ... (thử /api/health lần ${attempt}/${max}, cách nhau 20 giây)`
          ),
        onRetrying: () => setWakeMessage("Máy chủ đã phản hồi, đang tải tệp lên lại..."),
      });
      setValidation(v);
      if (v.upload_id) setUploadId(v.upload_id);
    } catch (err) {
      setRunError(err instanceof Error ? err.message : "Lỗi tải lên tệp.");
    } finally {
      setValidating(false);
      setWakeMessage(null);
    }
  }

  async function handleRunAgent() {
    setRunning(true);
    setRunError(null);
    setWakeMessage(null);
    try {
      const res = await executeWithServerWake(
        () => runAgentPipeline({ mode, sessionId, uploadId }),
        {
          onWaking: (attempt, max) =>
            setWakeMessage(
              `Đang đánh thức máy chủ... (thử /api/health lần ${attempt}/${max}, cách nhau 20 giây)`
            ),
          onRetrying: () => setWakeMessage("Máy chủ đã sẵn sàng, đang chạy lại Agent..."),
        }
      );
      setSessionId(res.session_id);
      setRunData((prev) => {
        if (res.pipeline.status !== "SUCCESS" && !res.reconciliation && prev?.reconciliation) {
          return {
            ...prev,
            session_id: res.session_id,
            has_preserved_previous_results: true,
            pipeline: {
              ...res.pipeline,
              preserved_previous_outputs_and_state: true,
            },
          };
        }
        return res;
      });
      if (res.pipeline.status === "SUCCESS") {
        setActiveTab("overview");
      }
      await loadLogs(res.session_id, includeProjectLog);
    } catch (err) {
      setRunError(err instanceof Error ? err.message : "Lỗi mạng khi chạy Agent.");
    } finally {
      setRunning(false);
      setWakeMessage(null);
    }
  }

  async function handleRunReplay() {
    if (!sessionId) return;
    setReplaying(true);
    setReplayError(null);
    setWakeMessage(null);
    try {
      const res = await executeWithServerWake(
        () => runReplayBatch({ sessionId, mode, uploadId }),
        {
          onWaking: (attempt, max) =>
            setWakeMessage(
              `Đang đánh thức máy chủ... (thử /api/health lần ${attempt}/${max}, cách nhau 20 giây)`
            ),
          onRetrying: () => setWakeMessage("Máy chủ đã sẵn sàng, đang chạy lại Replay..."),
        }
      );
      setReplayData(res);
      setActiveTab("replay");
      await loadLogs(sessionId, includeProjectLog);
    } catch (err) {
      setReplayError(err instanceof Error ? err.message : "Lỗi mạng khi chạy Replay.");
    } finally {
      setReplaying(false);
      setWakeMessage(null);
    }
  }

  async function loadLogs(sid?: string, includeProj = false) {
    setLoadingLogs(true);
    try {
      const res = await fetchRunLogs(sid, includeProj);
      setLogs(res.entries);
    } catch {
      // keep existing logs on transient failure
    } finally {
      setLoadingLogs(false);
    }
  }

  useEffect(() => {
    void handleSelectBuiltin();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (activeTab === "logs") {
      void loadLogs(sessionId, includeProjectLog);
    }
  }, [activeTab, sessionId, includeProjectLog]);

  const kpiOverall = runData?.kpi?.overall?.[0] || null;
  const recon = runData?.reconciliation || null;
  const pipeline = runData?.pipeline || null;
  const hasPriorValidResults = Boolean(recon && kpiOverall);
  const validationMissing = parseMissingSchemaDetails(validation?.schema_error);
  const g1FailureInfo = parseMissingSchemaDetails(
    pipeline?.error || pipeline?.gates?.G1?.detail || null
  );

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
      {/* Header */}
      <header className="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col justify-between gap-3 md:flex-row md:items-center">
          <div>
            <span className="inline-block rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700">
              DA301 • Đề 06 • Dữ liệu giả lập Chuỗi thời trang Sắc Việt
            </span>
            <h1 className="mt-1.5 text-xl font-bold text-slate-900 sm:text-2xl">
              Data Analytics Agent — Giảm giá & Cơ cấu Doanh thu Thời trang
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Trả lời câu hỏi:{" "}
              <strong className="text-slate-800">
                &ldquo;Các nhóm hàng và kênh bán đóng góp thế nào vào thay đổi lợi nhuận gộp giữa
                quý III và quý IV/2025 khi mức giảm giá thay đổi?&rdquo;
              </strong>
            </p>
          </div>
          <div className="flex flex-col items-start text-xs text-slate-500 md:items-end">
            <span>Tính toán 100% bằng Python 3.11 + Decimal (ROUND_HALF_UP)</span>
            <span>Không dùng số liệu tĩnh làm sẵn — mọi số sinh trực tiếp từ lần chạy hiện tại</span>
            {sessionId && (
              <span className="mt-1 rounded bg-slate-100 px-2 py-0.5 font-mono text-slate-700">
                Phiên: {sessionId}
              </span>
            )}
          </div>
        </div>
      </header>

      {/* Section 1: Data Input & Schema Validation */}
      <section className="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-bold text-slate-900">
          1. Chọn nguồn dữ liệu & Kiểm tra Schema ngay lập tức (Chốt G1)
        </h2>

        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <button
            type="button"
            disabled={isBusy}
            onClick={() => void handleSelectBuiltin()}
            className={`rounded-lg border p-4 text-left transition disabled:cursor-not-allowed disabled:opacity-60 ${
              mode === "builtin"
                ? "border-blue-600 bg-blue-50/70 ring-1 ring-blue-600"
                : "border-slate-200 hover:bg-slate-50"
            }`}
          >
            <div className="text-sm font-semibold text-slate-900">
              (a) Dùng bộ dữ liệu De_06 có sẵn
            </div>
            <p className="mt-1 text-xs text-slate-600">
              Đọc trực tiếp từ thư mục <code>data/raw/</code> đi kèm (48.480 dòng giao dịch 2025 +
              danh mục + sự kiện + chỉ tiêu).
            </p>
          </button>

          <label
            className={`rounded-lg border p-4 text-left transition ${
              isBusy ? "cursor-not-allowed opacity-60" : "cursor-pointer"
            } ${
              mode === "upload"
                ? "border-blue-600 bg-blue-50/70 ring-1 ring-blue-600"
                : "border-slate-200 hover:bg-slate-50"
            }`}
          >
            <div className="text-sm font-semibold text-slate-900">
              (b) Tải lên các tệp CSV / JSON từ máy
            </div>
            <p className="mt-1 text-xs text-slate-600">
              Chọn đồng thời các tệp (source_A.csv, source_B.csv, schema_mapping.json, units, items,
              parties, events, targets, context). Hệ thống kiểm tra schema ngay khi chọn.
            </p>
            <input
              type="file"
              multiple
              disabled={isBusy}
              accept=".csv,.json"
              onChange={(e) => void handleFileUpload(e)}
              className="mt-2 block w-full text-xs text-slate-600 file:mr-3 file:rounded file:border-0 file:bg-blue-600 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-white hover:file:bg-blue-700 disabled:cursor-not-allowed"
            />
          </label>
        </div>

        {/* Checklist & Live G1 Result */}
        {validating && (
          <p className="mt-3 text-xs text-blue-700">Đang kiểm tra tệp và schema Chốt G1...</p>
        )}

        {validation && (
          <div className="mt-4">
            <div
              className={`mb-3 rounded-lg border px-3.5 py-2.5 text-xs ${
                validation.schema_valid
                  ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                  : "border-rose-200 bg-rose-50 text-rose-900"
              }`}
            >
              <strong>
                Trạng thái Schema (G1):{" "}
                {validation.schema_valid ? "HỢP LỆ — Sẵn sàng chạy Agent" : "KHÔNG HỢP LỆ (THIẾU CỘT / TỆP)"}
              </strong>
              <div className="mt-0.5">
                {validation.schema_valid ? validation.gate_g1_detail : validation.schema_error}
              </div>
              {!validation.schema_valid && validationMissing.missingColumns.length > 0 && (
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <span className="font-semibold">
                    Tên cột thiếu
                    {validationMissing.fileName ? ` trong ${validationMissing.fileName}` : ""}:
                  </span>
                  {validationMissing.missingColumns.map((col) => (
                    <code
                      key={col}
                      className="rounded border border-rose-300 bg-white px-2 py-0.5 font-mono font-bold text-rose-800"
                    >
                      {col}
                    </code>
                  ))}
                </div>
              )}
            </div>

            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
              {validation.checklist.map((item) => (
                <div
                  key={item.name}
                  className={`rounded-md border px-2.5 py-2 text-xs ${
                    item.present
                      ? "border-emerald-200 bg-emerald-50/40"
                      : item.required
                      ? "border-rose-200 bg-rose-50/40"
                      : "border-slate-200 bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1 font-mono font-semibold">
                    <span className="truncate">{item.name}</span>
                    <span>{item.present ? "✓" : item.required ? "✗" : "—"}</span>
                  </div>
                  <div className="mt-0.5 truncate text-[11px] text-slate-500">
                    {item.present ? fmtBytes(item.size_bytes) : item.required ? "Thiếu (bắt buộc)" : "Tuỳ chọn"}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Action Buttons */}
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={isBusy || validating}
            onClick={() => void handleRunAgent()}
            className="rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {running
              ? `Đang chạy Agent (${fmtElapsed(elapsedSec)})...`
              : "Chạy Agent"}
          </button>

          <button
            type="button"
            disabled={isBusy || validating || !sessionId || !hasPriorValidResults}
            onClick={() => void handleRunReplay()}
            className="rounded-lg border border-indigo-600 bg-white px-4 py-2.5 text-sm font-semibold text-indigo-700 transition hover:bg-indigo-50 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {replaying
              ? `Đang chạy Replay (${fmtElapsed(elapsedSec)})...`
              : "Chạy Replay (replay_batch.csv)"}
          </button>

          {sessionId && runData && runData.downloadables.length > 0 && (
            <a
              href={apiUrl(`/api/download-zip/${sessionId}`)}
              className="rounded-lg border border-emerald-600 bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-700"
            >
              Tải toàn bộ kết quả (.ZIP)
            </a>
          )}
        </div>

        {(isBusy || wakeMessage) && (
          <div className="mt-3 rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-xs text-blue-950">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-semibold">
                <span className="inline-block h-2.5 w-2.5 animate-pulse rounded-full bg-blue-600" />
                <span>
                  {isBusy
                    ? "Đang xử lý toàn bộ 48.480 dòng, mất khoảng 1–2 phút. Lần đầu máy chủ miễn phí có thể cần thêm khoảng 1 phút để khởi động."
                    : wakeMessage}
                </span>
              </div>
              {isBusy && (
                <span className="rounded bg-white px-2.5 py-1 font-mono text-xs font-bold text-blue-800 ring-1 ring-blue-200">
                  Thời gian: {fmtElapsed(elapsedSec)} ({elapsedSec}s)
                </span>
              )}
            </div>
            {isBusy && wakeMessage && (
              <div className="mt-2 rounded border border-amber-300 bg-amber-50 px-3 py-1.5 font-medium text-amber-900">
                {wakeMessage}
              </div>
            )}
          </div>
        )}

        {runError && (
          <div className="mt-3 rounded-lg border border-rose-300 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-900">
            <strong>Lỗi kết nối / thực thi:</strong> {runError}
          </div>
        )}
      </section>

      {/* Section 2: Step Progress & 4 Gates Status */}
      {pipeline && (
        <section className="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold text-slate-900">
              2. Tiến trình Pipeline & Trạng thái 4 Chốt kiểm tra
            </h2>
            <div className="flex items-center gap-2 text-xs">
              <span
                className={`rounded-full border px-2.5 py-0.5 font-semibold ${badgeClass(
                  pipeline.status
                )}`}
              >
                {statusVi(pipeline.status)} ({pipeline.status})
              </span>
              <span className="text-slate-500">Tổng thời gian: {pipeline.duration_sec}s</span>
            </div>
          </div>

          {pipeline.status !== "SUCCESS" && (
            <div className="mt-3 rounded-lg border border-rose-300 bg-rose-50 p-3.5 text-xs text-rose-900">
              <div className="font-bold">
                Pipeline dừng tại chốt {pipeline.failed_gate || "N/A"} — Trạng thái:{" "}
                {statusVi(pipeline.status)}
              </div>
              {pipeline.failed_gate === "G1" && g1FailureInfo.missingColumns.length > 0 && (
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <span className="font-semibold">
                    Tên cột thiếu
                    {g1FailureInfo.fileName ? ` trong ${g1FailureInfo.fileName}` : ""}:
                  </span>
                  {g1FailureInfo.missingColumns.map((col) => (
                    <code
                      key={col}
                      className="rounded border border-rose-300 bg-white px-2 py-0.5 font-mono font-bold text-rose-800"
                    >
                      {col}
                    </code>
                  ))}
                </div>
              )}
              <div className="mt-1.5">{pipeline.error}</div>
              <div className="mt-2 rounded border border-emerald-200 bg-emerald-50 px-3 py-1.5 font-semibold text-emerald-900">
                ✓ Chạy dừng, kết quả hợp lệ trước đó được giữ nguyên.
                {hasPriorValidResults
                  ? " Bạn vẫn có thể xem toàn bộ kết quả hợp lệ của lần chạy trước ở các thẻ bên dưới."
                  : " (Chưa có kết quả hợp lệ trước đó trong phiên này.)"}
              </div>
            </div>
          )}

          {pipeline.warnings.length > 0 && (
            <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <strong>Cảnh báo kiểm soát:</strong>
              <ul className="mt-1 list-disc pl-5">
                {pipeline.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          {/* 4 Steps */}
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {STEP_LABELS.map(({ key, label }) => {
              const st = pipeline.steps[key];
              const status = String(st?.status || "SKIPPED");
              const dur = st?.duration_sec !== undefined ? `${st.duration_sec}s` : "—";
              return (
                <div key={key} className="rounded-lg border border-slate-200 p-3">
                  <div className="text-xs font-semibold text-slate-800">{label}</div>
                  <div className="mt-2 flex items-center justify-between text-xs">
                    <span className={`rounded border px-2 py-0.5 font-medium ${badgeClass(status)}`}>
                      {statusVi(status)}
                    </span>
                    <span className="font-mono text-slate-500">{dur}</span>
                  </div>
                </div>
              );
            })}
          </div>

          {/* 4 Gates */}
          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {(["G1", "G2", "G3", "G4"] as const).map((gk) => {
              const g = pipeline.gates[gk];
              const gStatus = g?.status || "NOT_RUN";
              return (
                <div key={gk} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-800">{GATE_LABELS[gk]}</span>
                    <span className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${badgeClass(gStatus)}`}>
                      {statusVi(gStatus)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[11px] leading-snug text-slate-600">
                    {g?.detail || "Chưa kích hoạt (pipeline đã dừng ở chốt trước)."}
                  </p>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Section 3: Main Tabs */}
      <div className="mb-4 flex flex-wrap gap-1.5 border-b border-slate-200 pb-2">
        {(
          [
            ["overview", "Tổng quan & KPI"],
            ["diagnose", "Phân rã Q3 → Q4"],
            ["charts", `Biểu đồ (${runData?.charts?.length || 0})`],
            ["reports", "Insights & Báo cáo"],
            ["replay", "Replay (2 lần)"],
            ["downloads", `Tải kết quả (${runData?.downloadables?.length || 0})`],
            ["logs", "Nhật ký chạy"],
          ] as [TabKey, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setActiveTab(key)}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              activeTab === key
                ? "bg-blue-700 text-white shadow-sm"
                : "bg-white text-slate-700 hover:bg-slate-100"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Tab Contents */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        {!hasPriorValidResults && activeTab !== "logs" && (
          <div className="py-10 text-center text-sm text-slate-500">
            {pipeline && pipeline.status !== "SUCCESS" ? (
              <>
                Chạy dừng ở chốt <strong>{pipeline.failed_gate || "kiểm tra"}</strong> và chưa có
                kết quả hợp lệ trước đó trong phiên này. Hãy chọn lại bộ dữ liệu hợp lệ rồi bấm{" "}
                <strong className="text-slate-800">&ldquo;Chạy Agent&rdquo;</strong>.
              </>
            ) : (
              <>
                Chưa có kết quả trong phiên hiện tại. Hãy chọn nguồn dữ liệu ở trên và bấm{" "}
                <strong className="text-slate-800">&ldquo;Chạy Agent&rdquo;</strong> để sinh số
                liệu trực tiếp từ mã Python.
              </>
            )}
          </div>
        )}

        {pipeline && pipeline.status !== "SUCCESS" && hasPriorValidResults && activeTab !== "logs" && (
          <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-900">
            <strong>Đang hiển thị kết quả hợp lệ được giữ nguyên từ lần chạy trước đó</strong> (lần
            chạy gần nhất đã dừng tại chốt {pipeline.failed_gate || "kiểm tra"}).
          </div>
        )}

        {/* TAB 1: OVERVIEW & KPI */}
        {activeTab === "overview" && runData && recon && kpiOverall && (
          <div className="space-y-6">
            <div>
              <h3 className="mb-3 text-sm font-bold uppercase tracking-wide text-slate-700">
                Đối soát số dòng (Reconciliation)
              </h3>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                {[
                  ["Tổng dòng gốc (raw)", fmtVnd(recon.raw_rows), "source_A + source_B"],
                  ["Dòng sạch (clean)", fmtVnd(recon.clean_rows), "COMPLETED/CANCELLED/RETURNED"],
                  ["Cách ly (quarantine)", fmtVnd(recon.quarantine_rows), "Mỗi dòng đếm đúng 1 lần"],
                  ["Trùng lặp (duplicates)", fmtVnd(recon.duplicate_rows), "Khử trùng theo record_id"],
                  [
                    "Ngoại lai giữ lại",
                    fmtVnd((recon.outlier_summary as Record<string, unknown>)?.total_flagged),
                    "IQR / P99 — hợp lệ",
                  ],
                ].map(([t, v, sub]) => (
                  <div key={String(t)} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                    <div className="text-xs text-slate-500">{t}</div>
                    <div className="mt-1 text-lg font-bold text-slate-900">{v}</div>
                    <div className="text-[11px] text-slate-500">{sub}</div>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <h3 className="mb-3 text-sm font-bold uppercase tracking-wide text-slate-700">
                6 KPI Chuẩn Toàn kỳ 2025 (kpi_overall.csv)
              </h3>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {[
                  ["Tổng doanh thu SUM(r)", `${fmtVnd(kpiOverall.total_revenue)} VNĐ`],
                  ["Tổng lợi nhuận gộp SUM(g)", `${fmtVnd(kpiOverall.total_gross_profit)} VNĐ`],
                  ["Biên lợi nhuận gộp SUM(g)/SUM(r)", fmtPct(kpiOverall.gross_margin)],
                  [
                    "Giá trị đơn hoàn tất bình quân",
                    `${fmtVnd(kpiOverall.avg_completed_order_value, 0)} VNĐ/đơn`,
                  ],
                  [
                    "Tỷ lệ hoàn thành chỉ tiêu",
                    `${fmtPct(kpiOverall.target_attainment_rate)} (${String(
                      kpiOverall.target_cells_covered || ""
                    )} ô)`,
                  ],
                  [
                    "KPI riêng: Tỷ lệ đề nghị đổi hàng",
                    fmtPct(kpiOverall.exchange_request_rate),
                  ],
                ].map(([label, val]) => (
                  <div key={label} className="rounded-lg border border-blue-100 bg-blue-50/40 p-3.5">
                    <div className="text-xs font-medium text-slate-600">{label}</div>
                    <div className="mt-1 text-lg font-bold text-blue-900">{val}</div>
                  </div>
                ))}
              </div>
            </div>

            {/* Q3 vs Q4 Overall Table */}
            {runData.diagnose && (
              <div>
                <h3 className="mb-3 text-sm font-bold uppercase tracking-wide text-slate-700">
                  So sánh Quý III vs Quý IV/2025 (cùng phạm vi cửa hàng)
                </h3>
                <div className="overflow-x-auto rounded-lg border border-slate-200">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="bg-slate-50">
                      <tr>
                        <th className="px-3 py-2 text-left font-semibold">Chỉ số</th>
                        <th className="px-3 py-2 text-right font-semibold">Q3/2025</th>
                        <th className="px-3 py-2 text-right font-semibold">Q4/2025</th>
                        <th className="px-3 py-2 text-right font-semibold">Δ (Q4 − Q3)</th>
                        <th className="px-3 py-2 text-right font-semibold">% Thay đổi</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {runData.diagnose.q3_q4_overall.map((r, i) => {
                        const isRate = r.unit === "tỷ lệ";
                        return (
                          <tr key={i} className="hover:bg-slate-50">
                            <td className="px-3 py-2 font-medium text-slate-800">
                              {String(r.label)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono">
                              {isRate ? fmtPct(r.q3_2025) : fmtVnd(r.q3_2025)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono">
                              {isRate ? fmtPct(r.q4_2025) : fmtVnd(r.q4_2025)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono font-semibold">
                              {isRate
                                ? `${Number(r.delta_q4_minus_q3) > 0 ? "+" : ""}${(
                                    Number(r.delta_q4_minus_q3) * 100
                                  ).toFixed(2)} điểm %`
                                : fmtSignedVnd(r.delta_q4_minus_q3)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono">
                              {fmtSignedPct(r.pct_change_vs_q3)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 2: DIAGNOSE DECOMPOSITION */}
        {activeTab === "diagnose" && runData?.diagnose && (
          <div className="space-y-6">
            <div className="rounded-lg border border-blue-200 bg-blue-50 px-3.5 py-2.5 text-xs text-blue-900">
              <strong>Nguyên tắc phân rã:</strong> Mỗi chiều (Nhóm hàng và Kênh bán) là một phân
              hoạch rời nhau độc lập có tổng ΔGP bằng đúng 100% chênh lệch tổng. Không cộng đóng góp
              của hai chiều khác nhau với nhau.
            </div>

            {(
              [
                ["Phân rã ΔGP theo Nhóm hàng (category)", runData.diagnose.decomp_category],
                ["Phân rã ΔGP theo Kênh bán (channel)", runData.diagnose.decomp_channel],
              ] as [string, Record<string, unknown>[]][]
            ).map(([title, rows]) => (
              <div key={title}>
                <h3 className="mb-2 text-sm font-bold text-slate-900">{title}</h3>
                <div className="overflow-x-auto rounded-lg border border-slate-200">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="bg-slate-50">
                      <tr>
                        <th className="px-3 py-2 text-left">Nhóm</th>
                        <th className="px-3 py-2 text-right">GP Q3 (VNĐ)</th>
                        <th className="px-3 py-2 text-right">GP Q4 (VNĐ)</th>
                        <th className="px-3 py-2 text-right">ΔGP (VNĐ)</th>
                        <th className="px-3 py-2 text-right">% Đóng góp Δ</th>
                        <th className="px-3 py-2 text-right">Δ Giảm giá</th>
                        <th className="px-3 py-2 text-right">Hiệu ứng Khối lượng</th>
                        <th className="px-3 py-2 text-right">Hiệu ứng Giảm giá</th>
                        <th className="px-3 py-2 text-right">Giá/Vốn/Mix</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {rows.map((r, idx) => (
                        <tr key={idx} className="hover:bg-slate-50">
                          <td className="px-3 py-2 font-mono font-bold text-slate-800">
                            {String(r.group)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">{fmtVnd(r.gp_q3)}</td>
                          <td className="px-3 py-2 text-right font-mono">{fmtVnd(r.gp_q4)}</td>
                          <td
                            className={`px-3 py-2 text-right font-mono font-bold ${
                              Number(r.delta_gp) < 0 ? "text-rose-700" : "text-emerald-700"
                            }`}
                          >
                            {fmtSignedVnd(r.delta_gp)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtSignedPct(r.contribution_to_total_delta_gp, 1)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {Number(r.delta_weighted_discount) > 0 ? "+" : ""}
                            {(Number(r.delta_weighted_discount) * 100).toFixed(2)} điểm %
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtSignedVnd(r.volume_effect_vnd)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtSignedVnd(r.discount_effect_vnd)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtSignedVnd(r.price_cost_mix_effect_vnd)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="mt-1.5 rounded border border-slate-200 bg-slate-50 px-3 py-1.5 text-[11px] text-slate-700">
                  <strong>Chú thích dấu (% đóng góp Δ):</strong> Khi tổng Δ lợi nhuận gộp âm (Q4
                  thấp hơn Q3), giá trị <code>% đóng góp Δ</code> <strong>dương (+)</strong> nghĩa
                  là nhóm đó góp vào mức <strong>GIẢM</strong> của lợi nhuận gộp; giá trị{" "}
                  <strong>âm (−)</strong> nghĩa là nhóm đó tăng lên và <strong>bù lại</strong> một
                  phần mức giảm chung.
                </p>
              </div>
            ))}

            {/* Collection age table */}
            <div>
              <h3 className="mb-2 text-sm font-bold text-slate-900">
                So sánh đa chiều nhóm Tuổi bộ sưu tập ≤ 90 ngày vs &gt; 90 ngày
              </h3>
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="px-3 py-2 text-left">Phạm vi</th>
                      <th className="px-3 py-2 text-left">Nhóm tuổi</th>
                      <th className="px-3 py-2 text-right">Đơn COMPLETED</th>
                      <th className="px-3 py-2 text-right">Doanh thu (VNĐ)</th>
                      <th className="px-3 py-2 text-right">Lợi nhuận gộp (VNĐ)</th>
                      <th className="px-3 py-2 text-right">Biên gộp</th>
                      <th className="px-3 py-2 text-right">LN/đơn (VNĐ)</th>
                      <th className="px-3 py-2 text-right">Giảm giá GQ</th>
                      <th className="px-3 py-2 text-right">Tỷ lệ đổi hàng</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {runData.diagnose.collection_age
                      .filter((r) => r.age_group !== "DIFF_GT90_MINUS_LE90")
                      .map((r, idx) => (
                        <tr key={idx} className="hover:bg-slate-50">
                          <td className="px-3 py-2 font-mono">{String(r.scope)}</td>
                          <td className="px-3 py-2 font-medium">{String(r.age_group)}</td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtVnd(r.completed_transactions)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtVnd(r.total_revenue)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtVnd(r.total_gross_profit)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtPct(r.gross_margin)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtVnd(r.gp_per_completed_txn)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtPct(r.weighted_discount_rate)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {fmtPct(r.exchange_request_rate)}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* TAB 3: CHARTS */}
        {activeTab === "charts" && runData && hasPriorValidResults && (
          <div className="grid gap-5 lg:grid-cols-2">
            {runData.charts.map((c) => (
              <div key={c.name} className="rounded-lg border border-slate-200 p-3">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <h4 className="text-xs font-bold text-slate-800">{c.title}</h4>
                  {sessionId && (
                    <a
                      href={apiUrl(`/api/download/${sessionId}/${c.download_path}`)}
                      className="rounded border border-slate-300 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                    >
                      Tải PNG
                    </a>
                  )}
                </div>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={c.data_url}
                  alt={c.title}
                  className="w-full rounded border border-slate-100"
                />
              </div>
            ))}
          </div>
        )}

        {/* TAB 4: REPORTS */}
        {activeTab === "reports" && runData && hasPriorValidResults && (
          <div>
            <div className="mb-4 flex flex-wrap gap-2">
              {(
                [
                  ["insights", "Insights & 2 Hành động (insights.md)"],
                  ["quality_report", "Báo cáo chất lượng (quality_report.md)"],
                  ["eda_narrative", "Báo cáo EDA (eda_narrative.md)"],
                  ["kpi_definitions", "Định nghĩa 6 KPI (kpi_definitions.md)"],
                  ["test_report", "Báo cáo kiểm thử (test_report.md)"],
                ] as const
              ).map(([k, lbl]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setReportDoc(k)}
                  className={`rounded-md border px-3 py-1.5 text-xs font-semibold ${
                    reportDoc === k
                      ? "border-blue-600 bg-blue-50 text-blue-800"
                      : "border-slate-200 text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
            <MarkdownView content={runData.markdown[reportDoc] || ""} />
          </div>
        )}

        {/* TAB 5: REPLAY */}
        {activeTab === "replay" && runData && hasPriorValidResults && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  Kiểm thử chạy lại & Bất biến (replay_batch.csv)
                </h3>
                <p className="text-xs text-slate-600">
                  Chạy 2 lần liên tiếp trên bản sao tạm của <code>state/</code> bằng chính{" "}
                  <code>skills/data_prep.py</code>, giữ nguyên KPI lịch sử 2025.
                </p>
              </div>
              <button
                type="button"
                disabled={isBusy || validating || !sessionId || !hasPriorValidResults}
                onClick={() => void handleRunReplay()}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {replaying
                  ? `Đang chạy Replay (${fmtElapsed(elapsedSec)})...`
                  : "Chạy Replay ngay"}
              </button>
            </div>

            {replaying && (
              <div className="rounded-lg border border-indigo-200 bg-indigo-50 px-3.5 py-2.5 text-xs text-indigo-950">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    Đang xử lý toàn bộ 48.480 dòng, mất khoảng 1–2 phút. Lần đầu máy chủ miễn phí
                    có thể cần thêm khoảng 1 phút để khởi động.
                  </span>
                  <span className="font-mono font-bold">
                    Thời gian: {fmtElapsed(elapsedSec)} ({elapsedSec}s)
                  </span>
                </div>
                {wakeMessage && (
                  <div className="mt-1.5 font-semibold text-amber-800">{wakeMessage}</div>
                )}
              </div>
            )}

            {replayError && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
                {replayError}
              </div>
            )}

            {replayData ? (
              <MarkdownView content={replayData.replay_report_md} />
            ) : (
              <p className="py-6 text-center text-xs text-slate-500">
                Bấm <strong>&ldquo;Chạy Replay ngay&rdquo;</strong> để thực thi kiểm thử 2 lần chạy
                trực tiếp trên trạng thái của phiên này.
              </p>
            )}
          </div>
        )}

        {/* TAB 6: DOWNLOADS */}
        {activeTab === "downloads" && runData && sessionId && hasPriorValidResults && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4">
              <div>
                <div className="text-sm font-bold text-emerald-900">
                  Tải trọn bộ kết quả phiên chạy (.ZIP)
                </div>
                <div className="text-xs text-emerald-800">
                  Bao gồm toàn bộ CSV sạch/cách ly/trùng/KPI/phân rã, 9 biểu đồ PNG, báo cáo MD,
                  test_report.md và run_log.jsonl.
                </div>
              </div>
              <a
                href={apiUrl(`/api/download-zip/${sessionId}`)}
                className="rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
              >
                Tải ZIP toàn bộ
              </a>
            </div>

            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {runData.downloadables.map((item) => (
                <a
                  key={item.path}
                  href={apiUrl(`/api/download/${sessionId}/${item.path}`)}
                  className="flex items-center justify-between rounded-lg border border-slate-200 px-3.5 py-2.5 text-xs transition hover:border-blue-400 hover:bg-blue-50/40"
                >
                  <div>
                    <div className="font-semibold text-slate-800">{item.label}</div>
                    <div className="text-[11px] text-slate-500">
                      {item.group} • {fmtBytes(item.size_bytes)}
                    </div>
                  </div>
                  <span className="font-semibold text-blue-700">Tải</span>
                </a>
              ))}
            </div>
          </div>
        )}

        {/* TAB 7: RUN LOGS */}
        {activeTab === "logs" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-slate-900">
                Nhật ký chạy (<code>logs/run_log.jsonl</code>)
              </h3>
              <div className="flex items-center gap-3 text-xs">
                <label className="flex items-center gap-1.5 text-slate-600">
                  <input
                    type="checkbox"
                    checked={includeProjectLog}
                    onChange={(e) => setIncludeProjectLog(e.target.checked)}
                  />
                  Hiển thị kèm nhật ký gốc dự án
                </label>
                <button
                  type="button"
                  onClick={() => void loadLogs(sessionId, includeProjectLog)}
                  className="rounded border border-slate-300 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                >
                  {loadingLogs ? "Đang tải..." : "Làm mới"}
                </button>
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="px-3 py-2 text-left">Thời điểm (UTC)</th>
                    <th className="px-3 py-2 text-left">Bước</th>
                    <th className="px-3 py-2 text-right">Dòng vào</th>
                    <th className="px-3 py-2 text-right">Dòng ra</th>
                    <th className="px-3 py-2 text-right">Thời gian</th>
                    <th className="px-3 py-2 text-left">Trạng thái</th>
                    <th className="px-3 py-2 text-left">Chi tiết</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {logs.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-3 py-6 text-center text-slate-500">
                        Chưa có bản ghi nhật ký nào trong phiên hiện tại.
                      </td>
                    </tr>
                  ) : (
                    logs.map((entry, idx) => (
                      <tr key={idx} className="hover:bg-slate-50">
                        <td className="whitespace-nowrap px-3 py-2 font-mono text-[11px] text-slate-600">
                          {entry.timestamp?.replace("T", " ").slice(0, 19) || "—"}
                        </td>
                        <td className="whitespace-nowrap px-3 py-2 font-mono font-semibold">
                          {entry.step || "—"}
                        </td>
                        <td className="px-3 py-2 text-right font-mono">
                          {entry.rows_in !== undefined ? fmtVnd(entry.rows_in) : "—"}
                        </td>
                        <td className="px-3 py-2 text-right font-mono">
                          {entry.rows_out !== undefined ? fmtVnd(entry.rows_out) : "—"}
                        </td>
                        <td className="px-3 py-2 text-right font-mono">
                          {entry.duration_sec !== undefined ? `${entry.duration_sec}s` : "—"}
                        </td>
                        <td className="whitespace-nowrap px-3 py-2">
                          <span
                            className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${badgeClass(
                              entry.status || ""
                            )}`}
                          >
                            {entry.status || "—"}
                          </span>
                        </td>
                        <td className="max-w-md truncate px-3 py-2 text-slate-600" title={entry.message}>
                          {entry.message || "—"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Footer */}
      <footer className="mt-8 rounded-xl border border-slate-200 bg-white px-5 py-4 text-xs text-slate-600 shadow-sm">
        <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
          <div>
            <span className="font-semibold text-slate-800">
              DA301 Đề 06 — Data Analytics Agent (Chuỗi thời trang giả lập Sắc Việt)
            </span>
            <span className="mx-2 text-slate-300">|</span>
            <a
              href={VERCEL_APP_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="text-blue-700 underline hover:text-blue-900"
            >
              Giao diện ({VERCEL_APP_URL})
            </a>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <a
              href={GITHUB_REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-blue-700 underline hover:text-blue-900"
            >
              GitHub Repository
            </a>
            <span className="text-slate-300">•</span>
            <a
              href={DISPLAY_API_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-blue-700 underline hover:text-blue-900"
            >
              API Render ({DISPLAY_API_URL})
            </a>
            <span className="text-slate-300">•</span>
            <a
              href={`${DISPLAY_API_URL}/api/health`}
              target="_blank"
              rel="noopener noreferrer"
              className="font-mono text-[11px] text-slate-600 underline hover:text-slate-900"
            >
              /api/health
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
