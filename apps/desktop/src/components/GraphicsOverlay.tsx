import { useRef } from "react";
import type { Brand, GraphicItem } from "../api/client";
import { boxOf, brandOf, type RenderOpts } from "../motion/engine";
import { previewAssets } from "../motion/preview";

interface Props {
  graphics: GraphicItem[];
  brand: Brand;
  selectedId: string | null;
  clockMs: number;
  onSelect: (id: string | null) => void;
  onChange: (id: string, patch: Partial<GraphicItem>) => void;
  children: React.ReactNode;
}

type Drag = { id: string; mode: "move" | "resize"; x0: number; y0: number; g: GraphicItem; rect: DOMRect };

/** Click a graphic on the 9:16 preview to select it; drag to move, drag the corner to resize. */
export function GraphicsOverlay({
  graphics,
  brand,
  selectedId,
  clockMs,
  onSelect,
  onChange,
  children,
}: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef<Drag | null>(null);
  const selected = graphics.find((g) => g.id === selectedId);
  const opts: RenderOpts = { outW: 1080, outH: 1920, brand: brandOf(brand), assets: previewAssets };

  const hit = (fx: number, fy: number): GraphicItem | undefined => {
    const active = graphics.filter((g) => clockMs >= g.start_ms && clockMs < g.end_ms);
    for (let i = active.length - 1; i >= 0; i--) {
      const b = boxOf(active[i], opts);
      if (fx >= b.x0 && fx <= b.x1 && fy >= b.y0 && fy <= b.y1) return active[i];
    }
    return undefined;
  };

  const start = (e: React.PointerEvent, mode: Drag["mode"], g: GraphicItem) => {
    const rect = ref.current?.getBoundingClientRect();
    if (!rect) return;
    e.stopPropagation();
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    drag.current = { id: g.id, mode, x0: e.clientX, y0: e.clientY, g, rect };
  };

  const onDown = (e: React.PointerEvent) => {
    const rect = ref.current?.getBoundingClientRect();
    if (!rect) return;
    const g = hit((e.clientX - rect.left) / rect.width, (e.clientY - rect.top) / rect.height);
    onSelect(g?.id ?? null);
    if (g) start(e, "move", g);
  };

  const onMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const dx = (e.clientX - d.x0) / d.rect.width;
    const dy = (e.clientY - d.y0) / d.rect.height;
    if (d.mode === "move") {
      onChange(d.id, { x: pos(d.g.x + dx), y: pos(d.g.y + dy) });
    } else {
      // Corner drag scales the whole graphic (its width sets the size; height follows the template).
      onChange(d.id, {
        w: round(Math.min(2, Math.max(0.04, d.g.w * (1 + (dx * 2) / Math.max(0.05, d.g.w))))),
      });
    }
  };

  const sb = selected && boxOf(selected, opts);
  const box = sb && {
    left: `${sb.x0 * 100}%`,
    top: `${sb.y0 * 100}%`,
    width: `${(sb.x1 - sb.x0) * 100}%`,
    height: `${(sb.y1 - sb.y0) * 100}%`,
    transform: `rotate(${selected?.rotation ?? 0}deg)`,
  };

  return (
    <div className="relative inline-block">
      {children}
      <div
        ref={ref}
        className="absolute inset-0"
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={() => {
          drag.current = null;
        }}
      >
        {selected && box && (
          <div
            className={`absolute cursor-move border-2 ${selected.approved ? "border-accent" : "border-ai"}`}
            style={box}
            onPointerDown={(e) => start(e, "move", selected)}
          >
            <div
              className="absolute -right-2 -bottom-2 size-4 cursor-nwse-resize rounded-sm bg-accent"
              onPointerDown={(e) => start(e, "resize", selected)}
            />
          </div>
        )}
      </div>
    </div>
  );
}

const round = (v: number) => Math.round(v * 10000) / 10000;
const pos = (v: number) => round(Math.min(1.5, Math.max(-0.5, v)));
