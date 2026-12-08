/** Motion engine types. The engine draws reel graphics for both the live preview and the
 * final render (headless Edge, plugin sf.motion): one implementation, identical frames. */

export type Ctx2D = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;

export type CardStyle = "glass" | "solid" | "neon" | "minimal";

/** Client brand kit: every template takes its colours, fonts and card look from here. */
export interface Brand {
  accent: string;
  up: string;
  down: string;
  text: string;
  card: CardStyle;
  card_color: string;
  font_display: string;
  font_body: string;
  radius: number; // 0..1
  glow: number; // 0..1
  shadow: number; // 0..1
}

export const DEFAULT_BRAND: Brand = {
  accent: "#FFD400",
  up: "#22D67A",
  down: "#FF4D6D",
  text: "#FFFFFF",
  card: "glass",
  card_color: "#0E1118",
  font_display: "Montserrat",
  font_body: "Inter",
  radius: 0.5,
  glow: 0.6,
  shadow: 0.7,
};

/** A graphic placed on the reel (GraphicItem@2 from the API). x/y = centre, w = width as
 * fractions of the output frame; the template defines the height. */
export interface MotionItem {
  id: string;
  template: string;
  params?: Record<string, unknown> | null;
  asset_id?: string | null;
  start_ms: number;
  end_ms: number;
  x: number;
  y: number;
  w: number;
  rotation?: number | null;
  anim_in: string;
  anim_out: string;
  idle?: string | null;
}

export type AssetRole = "main" | "base" | "reveal";

export interface ImageLike {
  width: number;
  height: number;
  source: CanvasImageSource;
}

/** Library files the templates may use (logos, pictures, chart data). */
export interface AssetSource {
  image(id: string, role: AssetRole): ImageLike | null;
  data(id: string): unknown | null;
  /** Frame of a library video clip at clip time ``ms`` (the source loops the clip); null while
   * loading. Preview: a <video> element; render: frames extracted by FFmpeg (plugin sf.motion). */
  video?(id: string, ms: number): ImageLike | null;
}

export const NO_ASSETS: AssetSource = { image: () => null, data: () => null };

export type ParamKind = "text" | "textarea" | "number" | "select" | "color" | "bool" | "asset";

export interface ParamSpec {
  key: string;
  kind: ParamKind;
  default: string | number | boolean | null;
  options?: readonly string[];
  min?: number;
  max?: number;
  step?: number;
  /** Filled in by the Hub (e.g. logo asset ids), not shown in the inspector. */
  hidden?: boolean;
  /** For kind "asset": which library kinds fit (logo, icon, picture, chart). */
  assetKinds?: readonly string[];
}

export type Params = Record<string, string | number | boolean | null>;

/** Everything a template needs to lay out and draw one frame (design units). */
export interface Frame {
  t: number; // ms since the graphic started
  dur: number; // total length, ms
  inMs: number; // length of the entrance animation
  p: Params;
  brand: Brand;
  assets: AssetSource;
  assetId: string | null;
  px: number; // device pixels per design unit (shadows/blur are not scaled by the transform)
  animIn: string; // the graphic's entrance preset (templates may sync inner motion to it)
  pulse: number; // 0..1 idle pulse, for glows
}

export interface Size {
  w: number;
  h: number;
}

export interface TemplateDefaults {
  w: number;
  duration_ms: number;
  anim_in: string;
  anim_out: string;
  idle: string;
  rotation?: number;
}

export interface Template {
  id: string;
  /** Design width: item.w of the output width maps to this many design units. */
  designW: number;
  /** Margin around the content for shadows and glows, design units. */
  pad: number;
  params: readonly ParamSpec[];
  defaults: TemplateDefaults;
  /** Content size in design units (may depend on text); the item's x/y is its centre. */
  size(ctx: Ctx2D, f: Frame): Size;
  draw(ctx: Ctx2D, f: Frame, size: Size): void;
}
