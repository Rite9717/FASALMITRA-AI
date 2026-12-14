import React from "react";

function SvgIcon({ size = 16, className = "", children }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`fm-icon ${className}`.trim()}
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

export function HomeIcon(props) {
  return (
    <SvgIcon {...props}>
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5" />
      <path d="M9.5 21v-6h5v6" />
    </SvgIcon>
  );
}

export function MicIcon(props) {
  return (
    <SvgIcon {...props}>
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 10a7 7 0 0 0 14 0" />
      <line x1="12" y1="17" x2="12" y2="21" />
      <line x1="8" y1="21" x2="16" y2="21" />
    </SvgIcon>
  );
}

export function ClipboardIcon(props) {
  return (
    <SvgIcon {...props}>
      <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
      <polyline points="14 3 14 8 19 8" />
      <line x1="9" y1="13" x2="15" y2="13" />
      <line x1="9" y1="17" x2="13" y2="17" />
    </SvgIcon>
  );
}

export function ChartBarIcon(props) {
  return (
    <SvgIcon {...props}>
      <line x1="4" y1="20" x2="20" y2="20" />
      <rect x="6" y="12" width="3" height="8" rx="0.5" />
      <rect x="11" y="7" width="3" height="13" rx="0.5" />
      <rect x="16" y="10" width="3" height="10" rx="0.5" />
    </SvgIcon>
  );
}

export function CalculatorIcon(props) {
  return (
    <SvgIcon {...props}>
      <rect x="5" y="3" width="14" height="18" rx="2" />
      <line x1="8" y1="7" x2="16" y2="7" />
      <line x1="8.5" y1="12" x2="10.5" y2="12" />
      <line x1="13.5" y1="12" x2="15.5" y2="12" />
      <line x1="8.5" y1="16" x2="10.5" y2="16" />
      <line x1="13.5" y1="16" x2="15.5" y2="16" />
    </SvgIcon>
  );
}

export function CheckShieldIcon(props) {
  return (
    <SvgIcon {...props}>
      <path d="M12 3 5 6v6c0 4.5 3 7.8 7 9 4-1.2 7-4.5 7-9V6l-7-3Z" />
      <polyline points="9 12 11 14 15 10" />
    </SvgIcon>
  );
}

export function ChatBubbleIcon(props) {
  return (
    <SvgIcon {...props}>
      <path d="M21 12a8 8 0 0 1-8 8H5l-2 2V12a8 8 0 0 1 8-8h2a8 8 0 0 1 8 8Z" />
      <line x1="8.5" y1="11" x2="15.5" y2="11" />
      <line x1="8.5" y1="14.5" x2="13" y2="14.5" />
    </SvgIcon>
  );
}

export function BookmarkIcon(props) {
  return (
    <SvgIcon {...props}>
      <path d="M6 4h12v17l-6-4-6 4V4Z" />
    </SvgIcon>
  );
}

export function CloudSunIcon(props) {
  return (
    <SvgIcon {...props}>
      <path d="M12 3v2" />
      <path d="M5.6 5.6 7 7" />
      <path d="M18.4 5.6 17 7" />
      <path d="M8 12a4 4 0 0 1 7.4-2" />
      <path d="M7 20h10a4 4 0 0 0 .5-7.97A5.5 5.5 0 0 0 6.8 13.5 3.5 3.5 0 0 0 7 20Z" />
    </SvgIcon>
  );
}

export function TruckIcon(props) {
  return (
    <SvgIcon {...props}>
      <rect x="2" y="6" width="13" height="10" rx="1" />
      <path d="M15 9h4l3 3v4h-7V9Z" />
      <circle cx="7" cy="18" r="2" />
      <circle cx="18" cy="18" r="2" />
    </SvgIcon>
  );
}

export function RefreshIcon(props) {
  return (
    <SvgIcon {...props}>
      <path d="M20 6v5h-5" />
      <path d="M4 18v-5h5" />
      <path d="M19.5 11A8 8 0 0 0 6.3 6.7L4 9" />
      <path d="M4.5 13a8 8 0 0 0 13.2 4.3L20 15" />
    </SvgIcon>
  );
}

export function VolumeIcon(props) {
  return (
    <SvgIcon {...props}>
      <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
      <path d="M15.5 8.5a5 5 0 0 1 0 7" />
      <path d="M18.5 6a8.5 8.5 0 0 1 0 12" />
    </SvgIcon>
  );
}

export function VolumeMuteIcon(props) {
  return (
    <SvgIcon {...props}>
      <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
      <line x1="22" y1="9" x2="16" y2="15" />
      <line x1="16" y1="9" x2="22" y2="15" />
    </SvgIcon>
  );
}

export function CalendarIcon(props) {
  return (
    <SvgIcon {...props}>
      <rect x="3" y="5" width="18" height="16" rx="2" />
      <line x1="16" y1="3" x2="16" y2="7" />
      <line x1="8" y1="3" x2="8" y2="7" />
      <line x1="3" y1="10" x2="21" y2="10" />
    </SvgIcon>
  );
}

export function SendIcon(props) {
  return (
    <SvgIcon {...props}>
      <line x1="22" y1="2" x2="11" y2="13" />
      <polygon points="22 2 15 22 11 13 2 9 22 2" />
    </SvgIcon>
  );
}
