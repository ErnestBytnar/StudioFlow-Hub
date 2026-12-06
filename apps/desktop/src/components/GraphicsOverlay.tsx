import { useRef } from "react";
import type { Asset, GraphicItem } from "../api/client";
import { graphicHeight } from "./PreviewCanvas";

interface Props {
  graphics: GraphicItem[];
  assets: Map<string, Asset>;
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
  assets,
  selectedId,
  clockMs,
  onSelect,
  onChange,
  children,
}: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef<Drag | null>(null);
  const selected = graphics.find((g) => g.id === selectedId);

  const hit = (fx: number, fy: number): GraphicItem | undefined => {
    const active = graphics.filter((g) => clockMs >= g.start_ms && clockMs < g.end_ms);
    for (let i = active.length - 1; i >= 0; i--) {
      const g = active[i];
      const h = graphicHeight(g, assets.get(g.asset_id));
      if (Math.abs(fx - g.x) <= g.w / 2 && Math.abs(fy - g.y) <= h / 2) return g;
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
      onChange(d.id, { w: round(Math.min(1.5, Math.max(0.04, d.g.w + dx * 2))) });
    }
  };

  const box = selected && {
    left: `${(selected.x - selected.w / 2) * 100}%`,
    top: `${(selected.y - graphicHeight(selected, assets.get(selected.asset_id)) / 2) * 100}%`,
    width: `${selected.w * 100}%`,
    height: `${graphicHeight(selected, assets.get(selected.asset_id)) * 100}%`,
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
