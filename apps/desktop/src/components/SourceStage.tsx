import { useRef } from "react";
import type { ReelSpec, Region } from "../api/client";
import { t } from "../i18n";
import { defaultRegion, fitCrop, slots } from "../lib/geometry";

const roleColor: Record<string, string> = { face: "#2EC5FF", chart: "#3CCB7F", main: "#2EC5FF" };

interface BoxProps {
  role: string;
  region: Region;
  aspectNorm: number; // w/h in normalized units
  onChange: (r: Region) => void;
}

function RegionBox({ role, region, aspectNorm, onChange }: BoxProps) {
  const start = useRef<{ x: number; y: number; r: Region; mode: "move" | "resize"; rect: DOMRect } | null>(
    null,
  );
  const onDown = (mode: "move" | "resize") => (e: React.PointerEvent) => {
    e.stopPropagation();
    const parent = (e.currentTarget as HTMLElement).closest("[data-stage]") as HTMLElement;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    start.current = { x: e.clientX, y: e.clientY, r: region, mode, rect: parent.getBoundingClientRect() };
  };
  const onMove = (e: React.PointerEvent) => {
    const s = start.current;
    if (!s) return;
    const dx = (e.clientX - s.x) / s.rect.width;
    const dy = (e.clientY - s.y) / s.rect.height;
    if (s.mode === "move") {
      onChange({
        ...s.r,
        x: Math.min(Math.max(0, s.r.x + dx), 1 - s.r.w),
        y: Math.min(Math.max(0, s.r.y + dy), 1 - s.r.h),
      });
    } else {
      let w = Math.max(0.05, s.r.w + dx);
      let h = w / aspectNorm;
      if (s.r.x + w > 1) {
        w = 1 - s.r.x;
        h = w / aspectNorm;
      }
      if (s.r.y + h > 1) {
        h = 1 - s.r.y;
        w = h * aspectNorm;
      }
      onChange({ ...s.r, w, h });
    }
  };
  const onUp = () => {
    start.current = null;
  };
  const c = roleColor[role] ?? "#fff";
  return (
    <div
      onPointerDown={onDown("move")}
      onPointerMove={onMove}
      onPointerUp={onUp}
      className="absolute cursor-move"
      style={{
        left: `${region.x * 100}%`,
        top: `${region.y * 100}%`,
        width: `${region.w * 100}%`,
        height: `${region.h * 100}%`,
        border: `2px solid ${c}`,
        boxShadow: "0 0 0 9999px rgba(0,0,0,0.0)",
        background: `${c}14`,
      }}
    >
      <span
        className="absolute left-0 top-0 px-1 text-[11px] font-semibold text-black"
        style={{ background: c }}
      >
        {t(`editor.${role}`)}
      </span>
      <div
        onPointerDown={onDown("resize")}
        onPointerMove={onMove}
        onPointerUp={onUp}
        className="absolute -right-1.5 -bottom-1.5 size-3 cursor-nwse-resize rounded-sm"
        style={{ background: c }}
      />
    </div>
  );
}

interface Props {
  spec: ReelSpec;
  srcW: number;
  srcH: number;
  onRegions: (regions: Record<string, Region>) => void;
  children: React.ReactNode; // the <video> or <img>
}

/** Source frame/video with draggable regions (face, chart) locked to each slot's aspect. */
export function SourceStage({ spec, srcW, srcH, onRegions, children }: Props) {
  const roles = spec.layout === "full" ? [] : slots(spec);
  return (
    <div>
      <div
        data-stage
        className="relative w-full select-none overflow-hidden rounded border border-line bg-black"
        style={{ aspectRatio: `${srcW} / ${srcH}` }}
      >
        {children}
        {roles.map((slot) => {
          const aspect = slot.w / slot.h;
          const region = fitCrop(
            spec.regions?.[slot.role] ?? defaultRegion(slot.role, aspect, srcW, srcH),
            srcW,
            srcH,
            aspect,
          );
          return (
            <RegionBox
              key={slot.role}
              role={slot.role}
              region={region}
              aspectNorm={(aspect * srcH) / srcW}
              onChange={(r) => onRegions({ ...(spec.regions ?? {}), [slot.role]: r })}
            />
          );
        })}
      </div>
      {roles.length > 0 && <p className="mt-1 text-xs text-lo">{t("editor.dragHint")}</p>}
    </div>
  );
}
