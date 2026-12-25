import React from "react";

const base = (size) => ({
  viewBox: "0 0 24 24",
  width: size,
  height: size,
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.75,
  strokeLinecap: "round",
  strokeLinejoin: "round",
});

export const IconSidebarCollapse = ({ size = 16 }) => (
  <svg {...base(size)}><rect x="3" y="3" width="18" height="18" rx="3" /><path d="M9 3v18" /><path d="m15 9-3 3 3 3" /></svg>
);
export const IconSidebarExpand = ({ size = 16 }) => (
  <svg {...base(size)}><rect x="3" y="3" width="18" height="18" rx="3" /><path d="M9 3v18" /><path d="m14 9 3 3-3 3" /></svg>
);
export const IconChatCollapse = ({ size = 16 }) => (
  <svg {...base(size)}><rect x="3" y="3" width="18" height="18" rx="3" /><path d="M15 3v18" /><path d="m9 9 3 3-3 3" /></svg>
);
export const IconChatExpand = ({ size = 15 }) => (
  <svg {...base(size)}><rect x="3" y="3" width="18" height="18" rx="3" /><path d="M15 3v18" /><path d="m10 9-3 3 3 3" /></svg>
);
export const IconSun = ({ size = 15 }) => (
  <svg {...base(size)}><circle cx="12" cy="12" r="4" /><path d="M12 2v2" /><path d="M12 20v2" /><path d="m4.93 4.93 1.41 1.41" /><path d="m17.66 17.66 1.41 1.41" /><path d="M2 12h2" /><path d="M20 12h2" /><path d="m6.34 17.66-1.41 1.41" /><path d="m19.07 4.93-1.41 1.41" /></svg>
);
export const IconMoon = ({ size = 15 }) => (
  <svg {...base(size)}><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" /></svg>
);
export const IconNotes = ({ size = 16 }) => (
  <svg {...base(size)}><rect x="4" y="4" width="16" height="16" rx="2.5" /><line x1="8" y1="9" x2="16" y2="9" /><line x1="8" y1="13" x2="16" y2="13" /><line x1="8" y1="17" x2="12.5" y2="17" /></svg>
);
export const IconBook = ({ size = 16 }) => (
  <svg {...base(size)}><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" /><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" /></svg>
);
export const IconStats = ({ size = 16 }) => (
  <svg {...base(size)}><line x1="18" y1="20" x2="18" y2="10" /><line x1="12" y1="20" x2="12" y2="4" /><line x1="6" y1="20" x2="6" y2="14" /></svg>
);
export const IconSettings = ({ size = 16 }) => (
  <svg {...base(size)}><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" /></svg>
);
export const IconExport = ({ size = 15 }) => (
  <svg {...base(size)}><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="7 10 12 15 17 10" /><line x1="12" y1="15" x2="12" y2="3" /></svg>
);
export const IconUpload = ({ size = 28 }) => (
  <svg {...base(size)} strokeWidth={1.6}><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="17 8 12 3 7 8" /><line x1="12" y1="3" x2="12" y2="15" /></svg>
);
export const IconSearch = ({ size = 14 }) => (
  <svg {...base(size)}><circle cx="11" cy="11" r="7" /><line x1="21" y1="21" x2="16.65" y2="16.65" /></svg>
);
export const IconPlus = ({ size = 14 }) => (
  <svg {...base(size)} strokeWidth={2}><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
);
export const IconClose = ({ size = 15 }) => (
  <svg {...base(size)} strokeWidth={1.9}><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg>
);
export const IconSplit = ({ size = 14 }) => (
  <svg {...base(size)}><path d="M16 3h5v5" /><path d="M8 3H3v5" /><path d="M12 22v-8.3a4 4 0 0 0-1.172-2.872L3 3" /><path d="m15 9 6-6" /></svg>
);
export const IconCheck = ({ size = 13 }) => (
  <svg {...base(size)} strokeWidth={2.2}><polyline points="20 6 9 17 4 12" /></svg>
);
export const IconVolume = ({ size = 13 }) => (
  <svg {...base(size)}><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" /></svg>
);
export const IconCopy = ({ size = 13 }) => (
  <svg {...base(size)}><rect x="9" y="9" width="13" height="13" rx="2" /><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" /></svg>
);
export const IconClock = ({ size = 12 }) => (
  <svg {...base(size)}><circle cx="12" cy="12" r="9" /><polyline points="12 7 12 12 15 14" /></svg>
);
export const IconEdit = ({ size = 13 }) => (
  <svg {...base(size)}><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" /><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" /></svg>
);
export const IconTrash = ({ size = 13 }) => (
  <svg {...base(size)}><polyline points="3 6 5 6 21 6" /><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" /><path d="M10 11v6" /><path d="M14 11v6" /></svg>
);
export const IconMsg = ({ size = 13 }) => (
  <svg {...base(size)}><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /></svg>
);
export const IconChevronDown = ({ size = 12 }) => (
  <svg {...base(size)} strokeWidth={2}><polyline points="6 9 12 15 18 9" /></svg>
);
export const IconChevronUp = ({ size = 12 }) => (
  <svg {...base(size)} strokeWidth={2}><polyline points="18 15 12 9 6 15" /></svg>
);
export const IconHistory = ({ size = 15 }) => (
  <svg {...base(size)}><circle cx="12" cy="12" r="9" /><polyline points="12 7 12 12 15.5 14" /></svg>
);
export const IconNewChat = ({ size = 15 }) => (
  <svg {...base(size)}><path d="M12 20h9" /><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" /></svg>
);
export const IconMic = ({ size = 15 }) => (
  <svg {...base(size)}><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" /><path d="M19 10v2a7 7 0 0 1-14 0v-2" /><line x1="12" y1="19" x2="12" y2="23" /><line x1="8" y1="23" x2="16" y2="23" /></svg>
);
export const IconPaperclip = ({ size = 15 }) => (
  <svg {...base(size)}><path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" /></svg>
);
export const IconSend = ({ size = 15 }) => (
  <svg {...base(size)} strokeWidth={2.2}><line x1="12" y1="19" x2="12" y2="5" /><polyline points="5 12 12 5 19 12" /></svg>
);
