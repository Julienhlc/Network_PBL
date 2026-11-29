import logoUrl from "../../src/assets/logo.png";

// Small inline icons (stroke-based, 20px grid) so the client ships no icon font.

function Svg({ children, size = 18 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

export function LogoMark({ size = 28 }) {
  return (
    <img
      src={logoUrl}
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      style={{ display: "block", objectFit: "contain" }}
    />
  );
}

export function SearchIcon() {
  return (
    <Svg size={16}>
      <circle cx="9" cy="9" r="5.5" />
      <path d="m13.2 13.2 3.3 3.3" />
    </Svg>
  );
}

export function PlusIcon() {
  return (
    <Svg size={16}>
      <path d="M10 4.5v11M4.5 10h11" />
    </Svg>
  );
}

export function HashIcon() {
  return (
    <Svg size={16}>
      <path d="M8 3.5 6.5 16.5M13.5 3.5 12 16.5M4 7.5h12.5M3.5 12.5H16" />
    </Svg>
  );
}

export function UsersIcon() {
  return (
    <Svg size={16}>
      <circle cx="7.5" cy="7" r="2.8" />
      <path d="M2.5 16c.5-2.7 2.5-4.2 5-4.2s4.5 1.5 5 4.2" />
      <path d="M13 4.6a2.6 2.6 0 0 1 0 5M14.5 12c1.6.5 2.6 1.9 3 4" />
    </Svg>
  );
}

export function LogoutIcon() {
  return (
    <Svg size={16}>
      <path d="M8 4H5.5A1.5 1.5 0 0 0 4 5.5v9A1.5 1.5 0 0 0 5.5 16H8" />
      <path d="M12 6.5 15.5 10 12 13.5M15.5 10H8" />
    </Svg>
  );
}

export function PaperclipIcon() {
  return (
    <Svg>
      <path d="m15.5 9.5-5.8 5.8a3.6 3.6 0 0 1-5.1-5.1l6.2-6.2a2.4 2.4 0 0 1 3.4 3.4l-6.2 6.2a1.2 1.2 0 0 1-1.7-1.7l5.6-5.6" />
    </Svg>
  );
}

export function SendIcon() {
  return (
    <Svg>
      <path d="M10 16V4M5 9l5-5 5 5" />
    </Svg>
  );
}

export function CloseIcon({ size = 16 }) {
  return (
    <Svg size={size}>
      <path d="m5.5 5.5 9 9M14.5 5.5l-9 9" />
    </Svg>
  );
}

export function BackIcon() {
  return (
    <Svg>
      <path d="M12 4.5 6.5 10l5.5 5.5" />
    </Svg>
  );
}

export function MoreIcon() {
  return (
    <Svg>
      <circle cx="5" cy="10" r=".6" fill="currentColor" />
      <circle cx="10" cy="10" r=".6" fill="currentColor" />
      <circle cx="15" cy="10" r=".6" fill="currentColor" />
    </Svg>
  );
}

export function ChatIcon() {
  return (
    <Svg size={28}>
      <path d="M4 6.5A2.5 2.5 0 0 1 6.5 4h7A2.5 2.5 0 0 1 16 6.5v4a2.5 2.5 0 0 1-2.5 2.5H9.5L6.3 15.6c-.4.3-1 0-1-.5V13A2.5 2.5 0 0 1 4 10.5z" />
    </Svg>
  );
}

export function SmileIcon() {
  return (
    <Svg size={16}>
      <circle cx="10" cy="10" r="6.5" />
      <path d="M7.3 11.6c.7.9 1.6 1.4 2.7 1.4s2-.5 2.7-1.4" />
      <path d="M7.6 8.1h.01M12.4 8.1h.01" strokeWidth="2.2" />
    </Svg>
  );
}

export function EditIcon() {
  return (
    <Svg size={16}>
      <path d="M12.8 4.2a1.6 1.6 0 0 1 2.3 2.3l-7.7 7.7-3 .7.7-3z" />
    </Svg>
  );
}

export function TrashIcon() {
  return (
    <Svg size={16}>
      <path d="M4.5 6h11M8 6V4.5h4V6M6 6l.7 9.5h6.6L14 6" />
    </Svg>
  );
}

export function SettingsIcon() {
  return (
    <Svg>
      <circle cx="10" cy="10" r="2.3" />
      <path d="M10 3v1.6M10 15.4V17M3 10h1.6M15.4 10H17M5 5l1.1 1.1M13.9 13.9 15 15M5 15l1.1-1.1M13.9 6.1 15 5" />
    </Svg>
  );
}

export function SparkleIcon() {
  return (
    <Svg size={16}>
      <path d="M10 3.5 11.4 8.6 16.5 10l-5.1 1.4L10 16.5l-1.4-5.1L3.5 10l5.1-1.4z" />
    </Svg>
  );
}

export function CheckIcon() {
  return (
    <Svg size={16}>
      <path d="m4.5 10.5 3.5 3.5 7.5-8" />
    </Svg>
  );
}
