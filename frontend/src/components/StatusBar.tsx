import type { OrbState } from "../three/colors";

export default function StatusBar({ state, label }: { state: OrbState; label: string }) {
  return (
    <div className="status-bar" role="status">
      <span className={`status-dot ${state}`} />
      <span>{label}</span>
    </div>
  );
}
