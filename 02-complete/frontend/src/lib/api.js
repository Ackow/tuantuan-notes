export const CAT_LABELS = { todo: "待办", note: "摘录", review: "复盘" };
export const VIEW_TITLES = { all: "全部记录", todo: "待办", note: "摘录", review: "复盘" };

export const PALETTES = [
  { id: "forest", name: "暖纸森绿", swatch: "#2D6A5E" },
  { id: "ocean", name: "海盐晴蓝", swatch: "#3461A8" },
  { id: "amber", name: "暮光琥珀", swatch: "#B05E3A" },
];

export const IS_STATIC = window.location.protocol === "file:";

export async function api(url, options = {}) {
  const isForm = options.body instanceof FormData;
  const headers = isForm ? { ...(options.headers || {}) } : { "Content-Type": "application/json", ...(options.headers || {}) };
  const res = await fetch(url, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `请求失败（HTTP ${res.status}）`);
  return data;
}

export function extractDueTag(title) {
  const m = String(title || "").match(/(今天|明天|后天|周[一二三四五六日天]|下周[一二三四五六日天]|\d{1,2}月\d{1,2}[日号])\s*(\d{1,2}:\d{2})?/);
  if (!m) return "";
  return `${m[1]}${m[2] ? " " + m[2] : ""} 截止`;
}

export function extractEnglishText(item) {
  const parts = [];
  const head = String(item.title || "").split(/[—\-–:：]/)[0].trim();
  if (/^[A-Za-z][A-Za-z\s'-]{1,40}$/.test(head)) parts.push(head);
  const en = String(item.detail || "").match(/[A-Za-z][A-Za-z0-9\s,'".!?;:-]{8,}/);
  if (en) parts.push(en[0].trim());
  return parts.join(". ");
}

export function shortTime(s) {
  return s ? String(s).slice(5, 16) : "";
}

export function pickNaturalVoice(isEnglish) {
  if (!("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices() || [];
  if (!voices.length) return null;
  const noveltyRe = /whisper|zarvox|trinoids|bubbles|boing|albert|bad news|good news|bahh|bells|cello|deranged|hysterical|organ|superstar|wobble|jester|ralph|kathy|junior|fred|albert|eddy|flo|grandma|grandpa|reed|rocko|sandy|shelley/i;
  const clean = voices.filter((v) => !noveltyRe.test(v.name));
  const pool = clean.length ? clean : voices;

  if (isEnglish) {
    const enPool = pool.filter((v) => /^en[-_]/i.test(v.lang));
    const preferredEn = ["Samantha", "Alex", "Daniel", "Karen", "Moira", "Google US English", "Microsoft Aria", "Microsoft Jenny"];
    for (const name of preferredEn) {
      const hit = enPool.find((v) => v.name.includes(name));
      if (hit) return hit;
    }
    return enPool.find((v) => /en[-_]US/i.test(v.lang)) || enPool[0] || null;
  }

  const zhPool = pool.filter((v) => /^zh[-_]/i.test(v.lang));
  const preferredZh = ["Tingting", "Ting-Ting", "Meijia", "Sinji", "Google 普通话", "Microsoft Xiaoxiao", "Microsoft Yunxi", "Yating"];
  for (const name of preferredZh) {
    const hit = zhPool.find((v) => v.name.includes(name));
    if (hit) return hit;
  }
  return zhPool.find((v) => /zh[-_]CN/i.test(v.lang)) || zhPool[0] || null;
}

export function cleanTextForSpeech(text) {
  return String(text || "")
    .replace(/```[\s\S]*?```/g, " 代码片段 ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/[#*_~>\[\]()]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function compressImageFile(file, maxSide = 1280, quality = 0.82) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("读取图片失败"));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("解析图片失败"));
      img.onload = () => {
        const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
        const w = Math.max(1, Math.round(img.width * scale));
        const h = Math.max(1, Math.round(img.height * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        canvas.getContext("2d").drawImage(img, 0, 0, w, h);
        resolve(canvas.toDataURL("image/jpeg", quality));
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

export function downloadTextFile(filename, content, mime = "text/plain;charset=utf-8") {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
