export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "").replace(/\/$/, "");
export const DEFAULT_RENDER_API_URL = "https://da301-de06-sac-viet-api.onrender.com";
export const GITHUB_REPO_URL = "https://github.com/DaoThiHaiNinh-B25DTQT055-byte/DA301-1-";
export const VERCEL_APP_URL = "https://da3011.vercel.app";
export const DISPLAY_API_URL = API_BASE || DEFAULT_RENDER_API_URL;

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export class ApiError extends Error {
  status?: number;
  isNetworkOrServerError: boolean;

  constructor(message: string, status?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.isNetworkOrServerError = !status || status >= 500 || status === 408 || status === 429;
  }
}

export interface FileCheckItem {
  name: string;
  required: boolean;
  desc: string;
  present: boolean;
  size_bytes: number;
  columns: string[];
}

export interface ValidationResponse {
  mode: "builtin" | "upload";
  source_label?: string;
  upload_id?: string;
  uploaded_files?: string[];
  schema_valid: boolean;
  gate_g1_detail: string | null;
  schema_error: string | null;
  checklist: FileCheckItem[];
}

export interface GateStatus {
  gate: string;
  status: string;
  detail: string;
  review_file?: string | null;
}

export interface ChartItem {
  name: string;
  title: string;
  size_bytes: number;
  data_url: string;
  download_path: string;
}

export interface DownloadableItem {
  path: string;
  label: string;
  group: string;
  size_bytes: number;
}

export interface RunResponse {
  session_id: string;
  has_preserved_previous_results?: boolean;
  pipeline: {
    run_id: string;
    timestamp: string;
    status: "SUCCESS" | "FAILED" | "NEEDS_HUMAN_REVIEW";
    failed_gate: string | null;
    error: string | null;
    preserved_previous_outputs_and_state: boolean;
    duration_sec: number;
    gates: Record<string, GateStatus>;
    steps: Record<string, Record<string, unknown>>;
    warnings: string[];
  };
  reconciliation: Record<string, unknown> | null;
  eda: {
    revenue_stats: Record<string, unknown>[];
    correlation: Record<string, unknown> | null;
    outliers_cases: Record<string, unknown>[];
    hypotheses: Record<string, unknown> | null;
  } | null;
  kpi: {
    overall: Record<string, unknown>[];
    by_month: Record<string, unknown>[];
    by_category: Record<string, unknown>[];
    by_channel: Record<string, unknown>[];
    by_region: Record<string, unknown>[];
  } | null;
  diagnose: {
    q3_q4_overall: Record<string, unknown>[];
    decomp_category: Record<string, unknown>[];
    decomp_channel: Record<string, unknown>[];
    decomp_region: Record<string, unknown>[];
    decomp_segment: Record<string, unknown>[];
    collection_age: Record<string, unknown>[];
    hypotheses_q3_q4: Record<string, unknown> | null;
  } | null;
  markdown: Record<string, string>;
  charts: ChartItem[];
  downloadables: DownloadableItem[];
}

export interface ReplayResponse {
  session_id: string;
  replay_result: {
    status: string;
    generated_at: string;
    reused_skill: string;
    run_1: Record<string, unknown>;
    run_2: Record<string, unknown>;
    sequential_double_upsert_check: Record<string, unknown>;
    idempotency_assertions: Record<string, boolean>;
  };
  replay_report_md: string;
}

export interface LogEntry {
  timestamp?: string;
  step?: string;
  rows_in?: number;
  rows_out?: number;
  duration_sec?: number;
  status?: string;
  message?: string;
  _source?: string;
}

export interface ParsedSchemaError {
  fileName: string | null;
  missingColumns: string[];
  rawMessage: string;
}

export function parseMissingSchemaDetails(message: string | null | undefined): ParsedSchemaError {
  const rawMessage = (message || "").trim();
  if (!rawMessage) {
    return { fileName: null, missingColumns: [], rawMessage: "" };
  }

  const fileMatch = rawMessage.match(/([A-Za-z0-9_.-]+\.(?:csv|json))/i);
  const fileName = fileMatch ? fileMatch[1] : null;

  const listMatch = rawMessage.match(/\[([^\]]+)\]/);
  const missingColumns = listMatch
    ? listMatch[1]
        .split(",")
        .map((token) => token.trim().replace(/^['"]|['"]$/g, ""))
        .filter(Boolean)
    : [];

  return { fileName, missingColumns, rawMessage };
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export async function checkHealth(): Promise<boolean> {
  try {
    const res = await fetch(apiUrl("/api/health"), { cache: "no-store" });
    return res.ok;
  } catch {
    return false;
  }
}

export async function wakeUpServer(
  onAttempt?: (attempt: number, maxAttempts: number) => void,
  maxAttempts = 3,
  delayMs = 20000
): Promise<boolean> {
  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    onAttempt?.(attempt, maxAttempts);
    const ok = await checkHealth();
    if (ok) return true;
    if (attempt < maxAttempts) {
      await sleep(delayMs);
    }
  }
  return false;
}

export async function executeWithServerWake<T>(
  action: () => Promise<T>,
  callbacks?: {
    onWaking?: (attempt: number, maxAttempts: number) => void;
    onRetrying?: () => void;
  }
): Promise<T> {
  try {
    return await action();
  } catch (err) {
    if (err instanceof ApiError && !err.isNetworkOrServerError) {
      throw err;
    }

    const awake = await wakeUpServer(callbacks?.onWaking, 3, 20000);
    if (!awake) {
      throw new ApiError(
        "Không thể kết nối tới máy chủ API sau 3 lần thử đánh thức (/api/health, cách nhau 20 giây). Vui lòng kiểm tra kết nối mạng hoặc thử lại sau ít phút."
      );
    }

    callbacks?.onRetrying?.();
    return await action();
  }
}

export async function validateBuiltin(): Promise<ValidationResponse> {
  const res = await fetch(apiUrl("/api/validate-builtin"), { cache: "no-store" });
  if (!res.ok) {
    throw new ApiError(`Lỗi kiểm tra bộ dữ liệu sẵn có (${res.status})`, res.status);
  }
  return res.json();
}

export async function uploadFiles(files: FileList, uploadId?: string): Promise<ValidationResponse> {
  const form = new FormData();
  Array.from(files).forEach((f) => form.append("files", f));
  if (uploadId) form.append("upload_id", uploadId);
  const res = await fetch(apiUrl("/api/upload"), { method: "POST", body: form });
  if (!res.ok) {
    throw new ApiError(`Lỗi tải lên tệp (${res.status})`, res.status);
  }
  return res.json();
}

export async function runAgentPipeline(params: {
  mode: "builtin" | "upload";
  sessionId?: string;
  uploadId?: string;
}): Promise<RunResponse> {
  const form = new FormData();
  form.append("mode", params.mode);
  if (params.sessionId) form.append("session_id", params.sessionId);
  if (params.uploadId) form.append("upload_id", params.uploadId);
  const res = await fetch(apiUrl("/api/run"), { method: "POST", body: form });
  if (!res.ok) {
    const txt = await res.text();
    throw new ApiError(`Lỗi chạy Agent (${res.status}): ${txt}`, res.status);
  }
  return res.json();
}

export async function runReplayBatch(params: {
  sessionId: string;
  mode: "builtin" | "upload";
  uploadId?: string;
}): Promise<ReplayResponse> {
  const form = new FormData();
  form.append("session_id", params.sessionId);
  form.append("mode", params.mode);
  if (params.uploadId) form.append("upload_id", params.uploadId);
  const res = await fetch(apiUrl("/api/replay"), { method: "POST", body: form });
  if (!res.ok) {
    const txt = await res.text();
    throw new ApiError(`Lỗi chạy Replay (${res.status}): ${txt}`, res.status);
  }
  return res.json();
}

export async function fetchRunLogs(
  sessionId?: string,
  includeProjectLog = false
): Promise<{ count: number; entries: LogEntry[] }> {
  const qs = new URLSearchParams();
  if (sessionId) qs.set("session_id", sessionId);
  if (includeProjectLog) qs.set("include_project_log", "true");
  const res = await fetch(apiUrl(`/api/logs?${qs.toString()}`), { cache: "no-store" });
  if (!res.ok) {
    throw new ApiError(`Không tải được nhật ký (${res.status})`, res.status);
  }
  return res.json();
}

export function fmtVnd(val: unknown, decimals = 0): string {
  if (val === null || val === undefined || val === "") return "NA";
  const num = Number(val);
  if (Number.isNaN(num)) return "NA";
  return num.toLocaleString("vi-VN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function fmtSignedVnd(val: unknown): string {
  if (val === null || val === undefined || val === "") return "NA";
  const num = Number(val);
  if (Number.isNaN(num)) return "NA";
  const prefix = num > 0 ? "+" : "";
  return `${prefix}${num.toLocaleString("vi-VN", { maximumFractionDigits: 0 })}`;
}

export function fmtPct(val: unknown, decimals = 2): string {
  if (val === null || val === undefined || val === "") return "NA";
  const num = Number(val);
  if (Number.isNaN(num)) return "NA";
  return `${(num * 100).toFixed(decimals)}%`;
}

export function fmtSignedPct(val: unknown, decimals = 2): string {
  if (val === null || val === undefined || val === "") return "NA";
  const num = Number(val);
  if (Number.isNaN(num)) return "NA";
  const prefix = num > 0 ? "+" : "";
  return `${prefix}${(num * 100).toFixed(decimals)}%`;
}

export function fmtBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function fmtElapsed(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}
