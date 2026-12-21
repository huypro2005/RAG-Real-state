import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import type { ListingHit, Mode, SearchConstraints } from "../api";
import { POI_LABELS, formatArea, formatDistance, formatPrice } from "../format";
import type { ChatMessage } from "../useChat";
import { MessageBubble } from "./MessageBubble";

interface Props {
  mode: Mode;
  onMode: (mode: Mode) => void;
  messages: ChatMessage[];
  constraints?: SearchConstraints | null;
  loading: boolean;
  selected: string | null;
  shown: ListingHit[];
  onSend: (text: string) => void;
  onReset: () => void;
  onSelect: (hit: ListingHit, group: ListingHit[]) => void;
}

const LEGAL_TEXT: Record<string, string> = {
  so_do_so_hong: "Sổ hồng/sổ đỏ",
  hop_dong_mua_ban: "HĐMB",
  dang_cho_so: "Đang chờ sổ",
};

interface FilterPill {
  key: string;
  label: string;
  removeCommand?: string;
}

function buildFilterPills(c: SearchConstraints | null | undefined): FilterPill[] {
  if (!c) return [];
  const pills: FilterPill[] = [];
  if (c.property_types.length > 0) {
    pills.push({ key: "type", label: c.property_types.join(", "), removeCommand: "loại nào cũng được" });
  }
  const areaCount = c.district_ids.length + c.new_ward_ids.length + (c.old_ward_ids?.length ?? 0);
  if (areaCount > 0) {
    pills.push({ key: "area", label: `${areaCount} khu vực`, removeCommand: "quận nào cũng được" });
  }
  if (c.price_min !== null && c.price_max !== null) {
    pills.push({ key: "price", label: `Giá ${formatPrice(c.price_min)} – ${formatPrice(c.price_max)}`, removeCommand: "bỏ giới hạn giá" });
  } else if (c.price_max !== null) {
    pills.push({ key: "price", label: `≤ ${formatPrice(c.price_max)}`, removeCommand: "bỏ giới hạn giá" });
  } else if (c.price_min !== null) {
    pills.push({ key: "price", label: `≥ ${formatPrice(c.price_min)}`, removeCommand: "bỏ giới hạn giá" });
  }
  if (c.area_min !== null || c.area_max !== null) {
    const label = c.area_min !== null && c.area_max !== null
      ? `${formatArea(c.area_min)} – ${formatArea(c.area_max)}`
      : c.area_min !== null ? `≥ ${formatArea(c.area_min)}` : `≤ ${formatArea(c.area_max as number)}`;
    pills.push({ key: "size", label, removeCommand: "bỏ giới hạn diện tích" });
  }
  if (c.bedrooms_min !== null) {
    pills.push({ key: "beds", label: `≥ ${c.bedrooms_min} PN`, removeCommand: "bỏ điều kiện phòng ngủ" });
  }
  if (c.floors_min !== null && c.floors_min !== undefined) {
    pills.push({ key: "floors", label: `≥ ${c.floors_min} tầng`, removeCommand: "mấy tầng cũng được" });
  }
  if (c.legal_groups && c.legal_groups.length > 0) {
    pills.push({
      key: "legal",
      label: c.legal_groups.map((g) => LEGAL_TEXT[g] ?? g).join(", "),
      removeCommand: "không cần sổ hồng",
    });
  }
  for (const poi of c.near_pois) {
    const name = POI_LABELS[poi.poi_type];
    pills.push({
      key: `poi-${poi.poi_type}`,
      label: `Gần ${name.toLowerCase()} ≤ ${formatDistance(poi.max_distance_m)}`,
      removeCommand: `bỏ điều kiện gần ${name.toLowerCase()}`,
    });
  }
  for (const place of c.near_places) {
    pills.push({
      key: `place-${place.name}`,
      label: `Quanh ${place.name} ≤ ${formatDistance(place.max_distance_m)}`,
      removeCommand: `bỏ điều kiện gần ${place.name}`,
    });
  }
  if (c.soft_query) {
    pills.push({ key: "soft", label: `Ưu tiên: ${c.soft_query}`, removeCommand: "bỏ sở thích mềm" });
  }
  return pills;
}

const MODES: [Mode, string][] = [
  ["recommendation", "Gợi ý"],
  ["prediction", "Dự đoán giá"],
];

// Câu mẫu bấm để gửi ngay khi hội thoại còn trống.
const EXAMPLES: Record<Mode, string[]> = {
  recommendation: ["Căn hộ Quận 7 dưới 3 tỷ", "Nhà riêng Gò Vấp tầm 5 tỷ", "Căn hộ 2 phòng ngủ gần bệnh viện"],
  prediction: ["Nhà riêng 60m2 Gò Vấp, 3 phòng ngủ", "Căn hộ 70m2 Quận 7, 2 phòng ngủ", "Đất 100m2 Thủ Đức, mặt tiền 5m"],
};

const COPY: Record<Mode, { title: string; intro: string; loading: string; reset: string }> = {
  recommendation: {
    title: "Bạn đang tìm nhà ở đâu?",
    intro: "Mô tả nhà bạn cần mua (khu vực, ngân sách, loại nhà…) hoặc thử một câu mẫu:",
    loading: "Đang tìm tin phù hợp…",
    reset: "Tìm lại từ đầu",
  },
  prediction: {
    title: "Căn nhà của bạn đáng giá bao nhiêu?",
    intro: "Mô tả nhà cần định giá (loại nhà, quận, diện tích…) hoặc thử một câu mẫu:",
    loading: "Đang định giá…",
    reset: "Định giá căn khác",
  },
};

export function ChatPanel({ mode, onMode, messages, constraints, loading, selected, shown, onSend, onReset, onSelect }: Props) {
  const [draft, setDraft] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const last = messages[messages.length - 1];
  const copy = COPY[mode];
  const filterPills = mode === "recommendation" ? buildFilterPills(constraints) : [];
  // Chip câu mẫu, nút nới điều kiện, "Dự đoán giá ngay": không gửi chồng khi đang chờ phản hồi.
  const sendNow = (text: string) => {
    if (!loading) onSend(text);
  };

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth" });
    // Cần thêm thông tin từ người dùng thì đưa con trỏ về ô nhập.
    if (last?.result?.status === "need_clarification" || last?.prediction?.status === "collecting") {
      inputRef.current?.focus();
    }
  }, [messages.length, loading, last]);

  useEffect(() => inputRef.current?.focus(), [mode]);

  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    const text = draft.trim();
    if (!text || loading) return;
    setDraft("");
    onSend(text);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <section className="chat">
      <header className="chat__header">
        <div className="chat__actions">
          <div role="group" aria-label="Chế độ" className="modes">
            {MODES.map(([value, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={mode === value}
                className={`modes__btn${mode === value ? " modes__btn--on" : ""}`}
                onClick={() => onMode(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <button type="button" className="btn btn--ghost" onClick={onReset} disabled={messages.length === 0}>
            {copy.reset}
          </button>
        </div>
      </header>
      {filterPills.length > 0 && (
        <div className="filters-bar" aria-label="Bộ lọc đang áp dụng">
          <span className="filters-bar__label">Đang lọc:</span>
          {filterPills.map((pill) => (
            <span key={pill.key} className="filter-chip">
              <span>{pill.label}</span>
              {pill.removeCommand && (
                <button
                  type="button"
                  disabled={loading}
                  aria-label={`Bỏ ${pill.label}`}
                  title={`Bỏ điều kiện "${pill.label}"`}
                  onClick={() => sendNow(pill.removeCommand as string)}
                >
                  ×
                </button>
              )}
            </span>
          ))}
        </div>
      )}
      <div className="chat__list" aria-live="polite">
        {messages.length === 0 && (
          <div className="chat__empty">
            <h2>{copy.title}</h2>
            <p>{copy.intro}</p>
            <ul className="examples">
              {EXAMPLES[mode].map((example) => (
                <li key={example}>
                  <button type="button" className="chip chip--example" onClick={() => sendNow(example)}>
                    {example}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {messages.map((message) => (
          <MessageBubble
            key={message.id}
            message={message}
            selected={selected}
            shown={shown}
            onSelect={onSelect}
            onSend={sendNow}
            isLast={message === last}
          />
        ))}
        {loading && (
          <p className="chat__loading">
            <span className="dots" aria-hidden="true"><i /><i /><i /></span>
            {copy.loading}
          </p>
        )}
        <div ref={endRef} />
      </div>
      <form className="chat__form" onSubmit={submit}>
        <p className="chat__hint" id="chat-hint">Enter để gửi · Shift+Enter xuống dòng</p>
        <textarea
          ref={inputRef}
          aria-label="Tin nhắn"
          aria-describedby="chat-hint"
          rows={2}
          value={draft}
          placeholder={mode === "prediction" ? "Mô tả căn nhà cần định giá…" : "Mô tả căn nhà bạn muốn mua…"}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
        />
        <button type="submit" className="btn btn--send" disabled={loading || !draft.trim()}>
          Gửi
        </button>
      </form>
    </section>
  );
}
