import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import type { AddressMode, ListingHit, Mode } from "../api";
import { awaitsReply } from "../format";
import type { ChatMessage } from "../useChat";
import { MessageBubble } from "./MessageBubble";

interface Props {
  mode: Mode;
  onMode: (mode: Mode) => void;
  addressMode: AddressMode;
  onAddressMode: (mode: AddressMode) => void;
  messages: ChatMessage[];
  loading: boolean;
  selected: string | null;
  shown: ListingHit[];
  onSend: (text: string) => void;
  onReset: () => void;
  onSelect: (hit: ListingHit, group: ListingHit[]) => void;
}

const MODES: [Mode, string][] = [
  ["recommendation", "Gợi ý"],
  ["prediction", "Dự đoán giá"],
];

const ADDRESS_MODES: [AddressMode, string][] = [
  ["old", "Địa chỉ cũ"],
  ["new", "Địa chỉ mới"],
];

// Câu mẫu bấm để gửi ngay khi hội thoại còn trống.
const EXAMPLES: Record<AddressMode, Record<Mode, string[]>> = {
  old: {
    recommendation: ["Căn hộ Quận 7 dưới 3 tỷ", "Nhà riêng Gò Vấp tầm 5 tỷ", "Căn hộ 2 phòng ngủ gần bệnh viện"],
    prediction: ["Nhà riêng 60m2 Gò Vấp, 3 phòng ngủ", "Căn hộ 70m2 Quận 7, 2 phòng ngủ", "Đất 100m2 Thủ Đức, mặt tiền 5m"],
  },
  new: {
    recommendation: ["Căn hộ phường Tân Hưng dưới 4 tỷ", "Nhà riêng phường Gò Vấp tầm 5 tỷ", "Căn hộ 2 phòng ngủ gần bệnh viện"],
    prediction: ["Nhà riêng 60m2 phường Bình Trưng, 3 phòng ngủ", "Căn hộ 70m2 phường Tân Hưng, 2 phòng ngủ", "Đất 100m2 phường Hiệp Bình"],
  },
};

// Tên cấp khu vực trong lời giới thiệu, theo công tắc địa chỉ.
const AREA_WORD: Record<AddressMode, string> = { old: "quận", new: "phường mới" };

const COPY: Record<Mode, { title: string; intro: (area: string) => string; loading: string; reset: string }> = {
  recommendation: {
    title: "Bạn đang tìm nhà ở đâu?",
    intro: (area) =>
      `Mô tả nhà bạn cần mua (${area}, ngân sách, loại nhà…). Mình sẽ hỏi thêm vài ý và chỉ tìm khi bạn nhắn “ok”. Thử một câu mẫu:`,
    loading: "Đang xử lý…",
    reset: "Tìm lại từ đầu",
  },
  prediction: {
    title: "Căn nhà của bạn đáng giá bao nhiêu?",
    intro: (area) => `Mô tả nhà cần định giá (loại nhà, ${area}, diện tích…) hoặc thử một câu mẫu:`,
    loading: "Đang định giá…",
    reset: "Định giá căn khác",
  },
};

interface ToggleGroupProps<T extends string> {
  label: string;
  options: [T, string][];
  value: T;
  onChange: (value: T) => void;
}

function ToggleGroup<T extends string>({ label, options, value, onChange }: ToggleGroupProps<T>) {
  return (
    <div role="group" aria-label={label} className="modes">
      {options.map(([option, text]) => (
        <button
          key={option}
          type="button"
          aria-pressed={value === option}
          className={`modes__btn${value === option ? " modes__btn--on" : ""}`}
          onClick={() => onChange(option)}
        >
          {text}
        </button>
      ))}
    </div>
  );
}

export function ChatPanel({
  mode, onMode, addressMode, onAddressMode, messages, loading, selected, shown, onSend, onReset, onSelect,
}: Props) {
  const [draft, setDraft] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const last = messages[messages.length - 1];
  const copy = COPY[mode];
  // Chip câu mẫu, nút nới điều kiện, "Dự đoán giá ngay": không gửi chồng khi đang chờ phản hồi.
  const sendNow = (text: string) => {
    if (!loading) onSend(text);
  };

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth" });
    // Cần thêm thông tin từ người dùng thì đưa con trỏ về ô nhập.
    if (awaitsReply(last?.result?.status ?? last?.prediction?.status)) {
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
          <ToggleGroup label="Chế độ" options={MODES} value={mode} onChange={onMode} />
          <button type="button" className="btn btn--ghost" onClick={onReset} disabled={messages.length === 0}>
            {copy.reset}
          </button>
        </div>
        <ToggleGroup label="Loại địa chỉ" options={ADDRESS_MODES} value={addressMode} onChange={onAddressMode} />
      </header>
      <div className="chat__list" aria-live="polite">
        {messages.length === 0 && (
          <div className="chat__empty">
            <h2>{copy.title}</h2>
            <p>{copy.intro(AREA_WORD[addressMode])}</p>
            <ul className="examples">
              {EXAMPLES[addressMode][mode].map((example) => (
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
            addressMode={addressMode}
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
