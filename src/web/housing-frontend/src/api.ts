// Kiểu và lời gọi API theo hợp đồng docs/tasks/chatbot-recommendation.md mục 1.
// Đơn vị như backend: giá triệu VND, diện tích m², khoảng cách mét.

export type PoiType = "truong_hoc" | "benh_vien" | "cho";
export type TurnStatus = "ok" | "need_clarification" | "out_of_scope" | "no_results" | "answered";

export interface ListingHit {
  listing_id: string;
  title: string;
  price: number;
  area: number;
  property_type: string | null;
  bedrooms: number | null;
  district_old: string | null;
  old_address: string | null;
  new_address: string | null;
  listing_url: string;
  posted_at: string | null;
  expired_at: string | null;
  poi_distances: Partial<Record<PoiType, number>>;
  place_distances?: Record<string, number>;
  similar_ids?: string[];
  quality_flags?: string[];
  latitude: number | null;
  longitude: number | null;
  coords_reliable: boolean;
  position: number;
  days_left: number | null;
}

export interface SearchConstraints {
  price_min: number | null;
  price_max: number | null;
  property_types: string[];
  district_ids: number[];
  new_ward_ids: number[];
  old_ward_ids?: number[];
  area_min: number | null;
  area_max: number | null;
  bedrooms_min: number | null;
  floors_min?: number | null;
  legal_groups?: string[];
  near_pois: { poi_type: PoiType; max_distance_m: number }[];
  near_places: { name: string; max_distance_m: number }[];
  soft_query: string | null;
}

export interface RelaxOption {
  field: string;
  description: string;
  result_count: number;
  message: string; // câu gửi lại nguyên văn để áp phương án này
}

export type Mode = "recommendation" | "prediction";

export interface PredictionEstimate {
  price_per_m2: number; // triệu VND/m²
  total_price: number; // triệu VND
  price_per_m2_low?: number; // khoảng tin cậy (phân vị các cây RF), triệu VND/m²
  price_per_m2_high?: number;
  distance_to_center_km: number;
  district_median_per_m2: number | null; // backend không có median của quận thì null
  median_by_type?: boolean; // true: median riêng của loại nhà này trong quận
  warnings?: string[]; // dữ liệu train thưa / ngoại suy / các cây bất đồng
}

export type PredictionStatus = "collecting" | "ready" | "predicted" | "out_of_scope";

export interface PredictionTurn {
  conversation_id: string;
  mode: "prediction";
  status: PredictionStatus;
  answer: string;
  summary: string;
  fields: Record<string, string | number | null>;
  missing: string[];
  prediction?: PredictionEstimate | null;
  suggestions?: string[]; // câu trả lời nhanh do backend chọn, hiện thành chip
}

export interface ChatTurnResult {
  conversation_id: string;
  status: TurnStatus;
  constraints?: SearchConstraints;
  listings: ListingHit[];
  referenced_ids: string[];
  relax_options: RelaxOption[];
  degraded: boolean;
  answer: string;
  summary: string;
  suggestions?: string[]; // vd. ứng viên địa điểm trùng tên, hiện thành chip
}

export interface StoredChatMessage {
  role: "user" | "assistant";
  text: string;
  result?: ChatTurnResult;
  prediction?: PredictionTurn;
}

export interface ChatHistoryResponse {
  conversation_id: string;
  mode: Mode;
  messages: StoredChatMessage[];
}

export interface MapProperties {
  kind: "listing" | "poi" | "place"; // place: địa điểm có tên đang lọc, kèm bán kính
  address?: string | null;
  radius_m?: number;
  position?: number;
  listing_id?: string;
  title?: string;
  price?: number;
  area?: number;
  reliable?: boolean;
  poi_type?: PoiType;
  name?: string;
  distance_m?: number;
  near_listing_id?: string;
}

export interface MapFeature {
  type: "Feature";
  geometry: { type: "Point"; coordinates: [number, number] }; // [lng, lat]
  properties: MapProperties;
}

export interface MapData {
  type: "FeatureCollection";
  features: MapFeature[];
  missing_ids: string[];
}

// VITE_API_URL chọn đích: backend thật (mặc định :8000) hoặc mock (`npm run mock`, PORT=8001).
export const API_URL: string = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
export const GOONG_TILES_KEY: string = import.meta.env.VITE_GOONG_MAPTILES_KEY ?? "";

const PREFIX = `${API_URL}/api/v1/recommend`;

/** Lấy `detail` dạng chuỗi của FastAPI (vd. 503 "Trợ lý tạm thời không phản hồi…") nếu có. */
async function errorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
    // 422 của Pydantic: mảng lỗi theo từng trường
    if (Array.isArray(body.detail)) {
      const messages = body.detail.map((item: { msg?: unknown }) => item?.msg).filter((msg) => typeof msg === "string");
      if (messages.length > 0) return `Dữ liệu chưa hợp lệ: ${messages.join("; ")}`;
    }
  } catch {
    // Thân lỗi không phải JSON: dùng mã trạng thái.
  }
  return `Máy chủ trả lỗi ${response.status}.`;
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new Error("Không kết nối được máy chủ. Kiểm tra backend (hoặc mock) đang chạy.");
  }
  if (!response.ok) {
    throw new Error(await errorDetail(response));
  }
  return (await response.json()) as T;
}

function postJson<T>(url: string, body: unknown): Promise<T> {
  return request<T>(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function sendChat(message: string, conversationId: string | null): Promise<ChatTurnResult> {
  return postJson<ChatTurnResult>(`${PREFIX}/chat`, {
    mode: "recommendation",
    message,
    ...(conversationId ? { conversation_id: conversationId } : {}),
  });
}

export function resetConversation(conversationId: string): Promise<{ conversation_id: string }> {
  return postJson(`${PREFIX}/reset`, { conversation_id: conversationId });
}

export function fetchMap(ids: string[], conversationId: string | null = null): Promise<MapData> {
  const query = new URLSearchParams({
    ids: ids.join(","),
    radius_m: "2000",
    poi_types: "truong_hoc,benh_vien,cho",
    ...(conversationId ? { conversation_id: conversationId } : {}),
  });
  return request<MapData>(`${PREFIX}/map?${query.toString()}`);
}

export function sendPrediction(message: string, conversationId: string | null): Promise<PredictionTurn> {
  return postJson<PredictionTurn>(`${API_URL}/api/v1/chat`, {
    mode: "prediction",
    message,
    ...(conversationId ? { conversation_id: conversationId } : {}),
  });
}

export function resetPrediction(conversationId: string): Promise<{ conversation_id: string }> {
  return postJson(`${API_URL}/api/v1/reset`, { conversation_id: conversationId });
}

export function fetchChatHistory(conversationId: string, mode: Mode): Promise<ChatHistoryResponse> {
  return request<ChatHistoryResponse>(
    `${API_URL}/api/v1/chat/${encodeURIComponent(conversationId)}?mode=${mode}`,
  );
}

// ---- Dashboard mô hình (docs/tasks/model-dashboard.md mục 1-2) ----
// Backend chỉ proxy Prediction Server, nên tên trường giữ nguyên như spec. Giá/m² tính bằng triệu VND.

export interface ModelMetrics {
  r2_log: number | null;
  mae: number | null;
  mape: number | null; // tỷ lệ (0,24 = 24%), như sklearn
}

export interface DashboardModelSummary {
  id: number;
  created_at: string;
  trigger: string; // bootstrap | ingest | manual
  status: string; // succeeded | running | failed | skipped
  is_active: boolean;
  best_candidate: string | null;
  train_rows: number | null;
  test_rows: number | null;
  metrics: ModelMetrics | null;
  has_charts: boolean;
}

export interface PriceBin { x0: number; x1: number; count: number }
export interface TypeStats { label: string; median: number; p10: number; p90: number; n: number }
export interface ScatterPoint { actual: number; predicted: number; type: number; district: number }
export interface FeatureImportanceItem { feature: string; importance: number; std: number }
export interface Candidate {
  name: string; cv_r2: number; cv_std: number; test_r2_log: number; mae: number; chosen: boolean;
}
export interface DistrictTypeMedian {
  district: number; district_name: string; property_type: number; label: string; median: number; n: number;
}

export interface GeoPoint { lat: number; lon: number; price_per_m2: number; area: number; type: number }
export interface GeoScatter {
  points: GeoPoint[]; // ≤ 1.200 điểm lấy mẫu có seed
  n_total: number;
  bounds: { lat: [number, number]; lon: [number, number] };
  price_clip: { p5: number; p95: number }; // thang màu cắt ở p5–p95
  center: { name: string; lat: number; lon: number }; // Nhà thờ Đức Bà
}

export interface ModelCharts {
  schema_version: number;
  approximate?: boolean; // dựng lại từ dữ liệu hiện tại, không đúng tập test gốc
  price_distribution: {
    unit: string;
    bins: PriceBin[];
    clipped_above: number;
    stats: { n: number; mean: number; median: number; p10: number; p90: number };
    by_type: Record<string, TypeStats>;
  };
  scatter: {
    points: ScatterPoint[];
    n_test: number; r2_log: number; mae: number; mape: number; residual_q90_log: number;
  };
  feature_importance: { method: string; items: FeatureImportanceItem[] };
  district_type_median?: DistrictTypeMedian[];
  geo_scatter?: GeoScatter | null; // phiên bản cũ chưa có
  candidates: Candidate[];
}

/** Chi tiết một phiên bản: thông tin phiên bản + `charts` (null khi chưa dựng). */
export interface DashboardModelDetail extends DashboardModelSummary {
  charts: ModelCharts | null;
}

const DASHBOARD = `${API_URL}/api/v1/dashboard/models`;

/** Danh sách phiên bản; chấp nhận cả mảng trần lẫn `{models: [...]}`. */
export async function fetchDashboardModels(): Promise<DashboardModelSummary[]> {
  const body = await request<DashboardModelSummary[] | { models: DashboardModelSummary[] }>(DASHBOARD);
  return Array.isArray(body) ? body : body.models;
}

/** `charts` + thông tin một phiên bản; chấp nhận thông tin phẳng hoặc lồng trong `model`. */
export async function fetchDashboardModel(id: number | "active"): Promise<DashboardModelDetail> {
  const body = await request<DashboardModelDetail & { model?: DashboardModelSummary }>(`${DASHBOARD}/${id}`);
  return { ...body.model, ...body, charts: body.charts ?? null };
}

// ---- Định giá bằng form (backend /api/v1/price, backend gọi tiếp Prediction Server) ----

export interface PriceOption { code: number; name: string }
export interface FieldBound { min: number; max: number; label: string; unit: string }
export type OptionalField = "bedrooms" | "frontage" | "floors";

export interface PriceOptions {
  property_types: PriceOption[];
  districts: PriceOption[];
  bounds: Record<"area" | OptionalField, FieldBound>;
  fields_by_type: Record<string, OptionalField[]>; // trường tùy chọn mô hình dùng cho từng loại nhà
  center: { lat: number; lon: number };
  hcm_bounds: { lat: [number, number]; lon: [number, number] };
}

export interface PriceLocation {
  latitude: number;
  longitude: number;
  source: "goong" | "district_centroid" | "user";
}

export interface PriceFormInput {
  property_code: number;
  district_code: number;
  area: number;
  address?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  frontage?: number | null;
  bedrooms?: number | null;
  floors?: number | null;
}

export interface PriceFormResult {
  estimate: PredictionEstimate;
  location: PriceLocation;
  used_fields: OptionalField[];
}

const PRICE = `${API_URL}/api/v1/price`;

export function fetchPriceOptions(): Promise<PriceOptions> {
  return request<PriceOptions>(`${PRICE}/options`);
}

export function geocodeAddress(districtCode: number, address: string, propertyCode: number | null): Promise<PriceLocation> {
  return postJson<PriceLocation>(`${PRICE}/geocode`, {
    district_code: districtCode,
    address,
    ...(propertyCode !== null ? { property_code: propertyCode } : {}),
  });
}

export function predictPrice(input: PriceFormInput): Promise<PriceFormResult> {
  return postJson<PriceFormResult>(`${PRICE}/predict`, input);
}
