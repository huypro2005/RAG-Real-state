import { useCallback, useState } from "react";
import type { AddressMode } from "./api";

const KEY = "housing-address-mode";

function stored(): AddressMode {
  try {
    return localStorage.getItem(KEY) === "new" ? "new" : "old";
  } catch {
    return "old"; // trình duyệt chặn localStorage: dùng mặc định
  }
}

/** Công tắc địa chỉ cũ/mới, một giá trị cho cả hai chế độ chat, nhớ qua các lần mở trang. */
export function useAddressMode() {
  const [addressMode, setAddressMode] = useState<AddressMode>(stored);

  const changeAddressMode = useCallback((next: AddressMode) => {
    setAddressMode(next);
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // Không lưu được thì lần sau về "Địa chỉ cũ".
    }
  }, []);

  return { addressMode, changeAddressMode };
}
