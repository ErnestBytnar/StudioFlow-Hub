"""API schemas (Pydantic v2). The UI's TypeScript types are generated from this OpenAPI."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel as _PydanticBase
from pydantic import ConfigDict, Field


class BaseModel(_PydanticBase):
    # Fields with defaults are always present in responses -> required in generated TS output types.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class Region(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)


class CaptionStyle(BaseModel):
    font: str = "Arial Black"
    size: int = Field(default=78, ge=20, le=240)
    color: str = "#FFFFFF"
    highlight: str = "#FFD400"
    outline: float = Field(default=7, ge=0, le=30)
    outline_color: str = "#000000"
    shadow: float = Field(default=0, ge=0, le=30)
    position: float = Field(default=0.40, ge=0.05, le=0.95)
    uppercase: bool = True
    punctuation: bool = False
    animation: Literal["none", "pop", "highlight", "pop_highlight", "reveal"] = "pop_highlight"
    max_chars: int = Field(default=16, ge=4, le=60)
    max_words: int = Field(default=3, ge=1, le=12)
    lines: int = Field(default=1, ge=1, le=2)
    # Motion-engine caption look (apps/desktop/src/motion/captions.ts) and how key words are chosen.
    preset: Literal["classic", "kinetic", "editorial", "clean"] = "classic"
    emphasis: Literal["auto", "manual", "off"] = "auto"


# Presets of the motion engine (apps/desktop/src/motion/presets.ts). "draw" = v1 charts.
AnimIn = Literal[
    "none", "fade", "pop", "slide_up", "slide_down", "slide_left", "slide_right", "zoom_blur", "wipe", "drop", "stamp",
    "draw",
]  # fmt: skip
AnimOut = Literal["none", "fade", "pop", "slide_up", "slide_down", "slide_left", "slide_right", "zoom_blur", "wipe"]
Idle = Literal["auto", "none", "float", "pulse", "sway"]


class Brand(BaseModel):
    """Client brand kit for graphics: colours, fonts and card look (saved with the format)."""

    accent: str = Field(default="#FFD400", pattern=r"^#[0-9A-Fa-f]{6}$")
    up: str = Field(default="#22D67A", pattern=r"^#[0-9A-Fa-f]{6}$")
    down: str = Field(default="#FF4D6D", pattern=r"^#[0-9A-Fa-f]{6}$")
    text: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    card: Literal["glass", "solid", "neon", "minimal"] = "glass"
    card_color: str = Field(default="#0E1118", pattern=r"^#[0-9A-Fa-f]{6}$")
    font_display: Literal["Montserrat", "Inter", "Bebas Neue"] = "Montserrat"
    font_body: Literal["Inter", "Montserrat"] = "Inter"
    radius: float = Field(default=0.5, ge=0, le=1)
    glow: float = Field(default=0.6, ge=0, le=1)
    shadow: float = Field(default=0.7, ge=0, le=1)


class GraphicDefaults(BaseModel):
    """Where and how new graphics appear (saved with the client's format)."""

    x: float = Field(default=0.78, ge=0, le=1)
    y: float = Field(default=0.22, ge=0, le=1)
    w: float = Field(default=0.26, gt=0, le=1.5)
    duration_ms: int = Field(default=2200, ge=200, le=60000)
    anim_in: AnimIn = "pop"
    anim_out: AnimOut = "fade"
    topics: bool = Field(default=True, description="Proponuj też ikony tematyczne (rakieta, wzrost, uwaga…)")
    camera: bool = Field(default=True, description="Proponuj zbliżenia kamery na akcentach i najazd na hook")
    recipe: str = Field(default="", description="Przepis efektów (effects/<id>.yaml); pusty = styl domowy")
    temperature: float = Field(default=0.3, ge=0, le=1, description="Spójny (0) ↔ Odważny (1)")
    max_still_ms: int = Field(default=3000, ge=1000, le=20000, description="Puste miejsce: tyle bez zmiany obrazu")


class GraphicItem(BaseModel):
    """GraphicItem@2: a motion template on the reel. x/y = centre, w = width; fractions of the
    output frame (the template sets the height). v1 items (a library picture) are ``image``."""

    id: str
    template: str = Field(default="image", pattern=r"^[a-z_]{2,40}$")
    params: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    asset_id: str | None = None
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    x: float = Field(ge=-0.5, le=1.5)
    y: float = Field(ge=-0.5, le=1.5)
    w: float = Field(gt=0, le=2)
    rotation: float = Field(default=0, ge=-45, le=45)
    anim_in: AnimIn = "pop"
    anim_out: AnimOut = "fade"
    idle: Idle = "auto"
    approved: bool = True  # False = proposed automatically (shown in the AI colour)
    note: str = ""
    change: str = ""  # id of the change set that proposed or edited it (ReelOps)


class CameraMove(BaseModel):
    """A camera move on the reel (ADR 0007): a smooth zoom on the speaker or the chart layer.
    Reel time; the zoom eases in, holds and eases out. In Resolve it is a jump zoom on its own
    clip, in the express render a smooth one."""

    id: str
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    zoom: float = Field(default=1.18, ge=1.0, le=2.5)
    ease_in_ms: int = Field(default=350, ge=0, le=5000)
    ease_out_ms: int = Field(default=450, ge=0, le=5000)
    target: Literal["speaker", "chart"] = "speaker"
    focus_x: float | None = Field(default=None, ge=0, le=1, description="Punkt, który stoi w miejscu (ułamek kadru)")
    focus_y: float | None = Field(default=None, ge=0, le=1)
    approved: bool = True  # False = proposed automatically (shown in the AI colour)
    note: str = ""
    change: str = ""


class FxItem(BaseModel):
    """An effect on the camera picture (ADR 0007 §3): a transition at a cut (whip, zoom, flash)
    or a picture effect (glitch, shake). Reel time; the peak (the cut of a transition) is at
    ``start_ms + lead_ms``. Burnt into the MP4, a marker in Resolve (it has its own transitions)."""

    id: str
    kind: Literal["whip", "zoom", "flash", "glitch", "shake"]
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    lead_ms: int = Field(default=0, ge=0, le=5000)
    strength: float = Field(default=1.0, ge=0.1, le=2.0)
    direction: Literal["left", "right"] = "left"
    approved: bool = True  # False = proposed automatically (shown in the AI colour)
    note: str = ""
    change: str = ""  # id of the change set that proposed it (ReelOps)


class EffectOut(BaseModel):
    """An effects recipe for the editor's cards (effects/*.yaml)."""

    id: str
    name: str
    icon: str = ""
    description: str = ""
    temperature_min: float = 0
    order: int = 100


class SuggestIn(BaseModel):
    """Proposals for a reel. Without fields: the format's recipe and the reel's current variant."""

    recipe: str | None = Field(default=None, description="Przepis; pusty tekst = styl domowy, brak = z formatu")
    temperature: float | None = Field(default=None, ge=0, le=1)
    reroll: bool = Field(default=False, description="Przelosuj: nowe warianty przy tej samej treści")
    ranges: list[tuple[int, int]] | None = Field(
        default=None, max_length=50, description="Tylko te fragmenty rolki [od, do] w ms (wypełnianie pustych miejsc)"
    )


class OutputSize(BaseModel):
    width: int = 1080
    height: int = 1920


class ColorSpec(BaseModel):
    """Colour of the camera material; S-Log3 gets our LUT to Rec.709 (MP4, Resolve, preview)."""

    input: Literal["rec709", "slog3"] = Field(default="rec709", description="Profil obrazu materiału")
    exposure: float = Field(default=0.0, ge=-2.0, le=2.0, description="Korekta ekspozycji w EV (tylko S-Log3)")


class AudioSpec(BaseModel):
    loudness: float | None = Field(
        default=-14.0, ge=-24.0, le=-9.0, description="Docelowa głośność w LUFS; brak = dźwięk bez zmian"
    )
    voice: bool = Field(default=False, description="Oczyszczenie głosu: bez dudnienia, lekka kompresja")


class ReelSpec(BaseModel):
    layout: Literal["face_chart", "single", "full"] = "face_chart"
    split: float = Field(default=0.42, ge=0.2, le=0.8)
    order: Literal["face_top", "chart_top"] = "face_top"
    regions: dict[str, Region] = Field(default_factory=dict)
    style: CaptionStyle = Field(default_factory=CaptionStyle)
    output: OutputSize = Field(default_factory=OutputSize)
    language: Literal["pl", "en"] = "pl"
    glossary: str = ""
    graphics: GraphicDefaults = Field(default_factory=GraphicDefaults)
    brand: Brand = Field(default_factory=Brand)
    cut_zoom: float = Field(
        default=1.15, ge=1.0, le=1.5, description="Przybliżenie co drugiej części po cięciu (1 = bez)"
    )
    color: ColorSpec = Field(default_factory=ColorSpec)
    audio: AudioSpec = Field(default_factory=AudioSpec)
    auto_cut: Literal["off", "pauses", "all"] = Field(
        default="off",
        description="Cięcie zaraz po przygotowaniu: pauzy i wypełniacze (streamy) albo także duble (surówka)",
    )


class Word(BaseModel):
    text: str
    start_ms: int
    end_ms: int
    emph: bool | None = None  # key word chosen in the editor; None = chosen automatically
    decor: str | None = Field(default=None, max_length=16)  # underline, marker, circle or an emoji


class CaptionChunk(BaseModel):
    id: str
    start_ms: int
    end_ms: int
    words: list[Word]
    approved: bool = False  # False = text straight from ASR (shown in the AI colour until checked)


class ReelSourceIn(BaseModel):
    kind: Literal["url", "file", "files"]
    url: str | None = None
    path: str | None = None
    paths: list[str] | None = Field(
        default=None, max_length=200, description="Kilka ujęć z aparatu (kind=files), łączone po kolei"
    )
    start: str | None = Field(default=None, description="Początek fragmentu, np. 1:02:03 lub 12:30")
    end: str | None = None


class FormatIn(BaseModel):
    client: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    spec: ReelSpec = Field(default_factory=ReelSpec)


class FormatOut(FormatIn):
    id: str
    updated_at: str | None = None


class ReelCreate(BaseModel):
    title: str | None = None
    format_id: str | None = None
    source: ReelSourceIn
    spec: ReelSpec | None = None
    hook: str | None = Field(default=None, max_length=200, description="Tekst hooka na start (np. z radaru)")


class ReelPatch(BaseModel):
    title: str | None = None
    spec: ReelSpec | None = None
    captions: list[CaptionChunk] | None = None
    graphics: list[GraphicItem] | None = None
    camera: list[CameraMove] | None = None
    fx: list[FxItem] | None = None
    in_ms: int | None = None
    out_ms: int | None = None


class ReelOut(BaseModel):
    id: str
    title: str
    format_id: str | None
    status: str
    source: dict[str, Any]
    spec: ReelSpec
    media: dict[str, Any] | None
    captions: list[CaptionChunk] | None
    graphics: list[GraphicItem]
    camera: list[CameraMove] = Field(default_factory=list)
    fx: list[FxItem] = Field(default_factory=list)
    variety: dict[str, Any] = Field(default_factory=dict)  # {reroll, recipe, fingerprint}
    changes: list[ChangeOut] = Field(default_factory=list)
    outputs: dict[str, Any]
    created_at: str | None
    updated_at: str | None


class RenderRequest(BaseModel):
    target: Literal["express", "resolve"]


class RestoreCutRequest(BaseModel):
    start_ms: int = Field(ge=0, description="Początek wyciętego fragmentu w czasie źródła")
    end_ms: int = Field(gt=0)


class RoughCutRequest(BaseModel):
    max_pause_ms: int = Field(default=220, ge=80, le=2000, description="Dłuższe pauzy są skracane do tej długości")
    retakes: bool = Field(default=True, description="Wycinaj duble (z powtórzonych zdań zostaje późniejsze)")


class JobOut(BaseModel):
    id: str
    recipe: str
    title: str
    status: Literal["queued", "running", "done", "failed", "cancelled"]
    progress: float
    message: str
    params: dict[str, Any]
    steps: list[dict[str, Any]]
    result: dict[str, Any] | None
    error: dict[str, Any] | None
    owner: str | None
    created_at: str | None
    started_at: str | None
    finished_at: str | None


class AppSettings(BaseModel):
    workspace: str
    asr_model: Literal["large-v3-turbo", "large-v3", "medium", "small", "tiny"] = "large-v3-turbo"
    asr_device: Literal["auto", "cpu", "cuda"] = "auto"
    asr_threads: int = Field(default=8, ge=1, le=28)
    ai_provider: Literal["claude", "gemini", "ollama", "none"] = Field(
        default="gemini", description="Kto ocenia momenty: darmowy Gemini, płatny Claude, lokalny model albo bez AI"
    )
    claude_model: str = "claude-opus-5-5"
    gemini_model: str = "gemini-4-hydrogen"
    ollama_model: str = "SpeakLeash/bielik-11b-v3.1-instruct:Q4_K_M"
    ollama_host: str = "http://127.0.0.1:11434"
    ai_budget_pln: float = Field(default=100, ge=0, le=100000, description="Miesięczny budżet na płatne AI")
    ai_autorun_max_pln: float = Field(
        default=2, ge=0, le=1000, description="Autopilot sam uruchamia płatne AI do tej kwoty za jeden film"
    )
    usd_pln: float = Field(default=4.0, gt=0, le=20, description="Kurs dolara do przeliczania kosztów")
    cache_limit_gb: float = Field(
        default=15, ge=2, le=500, description="Ile miejsca może zająć cache Huba (pliki pośrednie, do odtworzenia)"
    )


class DiskInfo(BaseModel):
    path: str
    free_gb: float
    total_gb: float
    level: Literal["ok", "warn", "critical"]


class PluginOut(BaseModel):
    id: str
    name: str
    version: str
    capabilities: list[str]


class SystemOut(BaseModel):
    version: str
    tools: dict[str, str]
    tools_missing: list[str]
    disks: list[DiskInfo]
    plugins: list[PluginOut]
    plugin_errors: dict[str, str]
    resolve: dict[str, Any]


class AssetOut(BaseModel):
    id: str
    client: str
    name: str
    tags: str
    kind: Literal["image", "icon", "logo", "chart", "video"]
    width: int
    height: int
    layers: list[str] = Field(description="Dostępne pliki: main, thumb, base, reveal, data (notowania wykresu)")
    source: dict[str, Any]
    created_at: str | None


class AssetImportIn(BaseModel):
    url: str = Field(min_length=8, max_length=4000)
    name: str = Field(min_length=1, max_length=300)
    client: str = ""
    tags: str = ""
    kind: Literal["image", "icon", "logo"] = "image"
    provider: str = Field(default="", description="np. iconify, coingecko, link")
    license: str = ""
    key: str = Field(default="", description="Identyfikator u dostawcy (np. noto:rocket) – bez duplikatów")


class StockSearchIn(BaseModel):
    """B-roll search in Pexels and Pixabay (plugin sf.stock; only the query goes out)."""

    query: str = Field(min_length=1, max_length=100)
    kind: Literal["video", "photo"] = "video"
    orientation: Literal["", "vertical", "horizontal", "square"] = ""
    page: int = Field(default=1, ge=1, le=50)


class StockPickIn(BaseModel):
    """A search result the editor picked: downloaded once and added to the library."""

    provider: Literal["pexels", "pixabay"]
    id: str = Field(min_length=1, max_length=40)
    kind: Literal["video", "photo"]
    file_url: str = Field(min_length=8, max_length=4000)
    name: str = Field(min_length=1, max_length=300)
    page_url: str = ""
    author: str = ""
    license: str = ""
    client: str = ""
    tags: str = ""


class ChartTheme(BaseModel):
    background: Literal["panel", "none"] = "panel"
    line: str | None = Field(default=None, description="Kolor linii; puste = zielony/czerwony wg zmiany")


class ChartIn(BaseModel):
    coin_id: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    symbol: str = Field(min_length=1, max_length=40)
    days: Literal["1", "7", "30", "90", "180", "365", "max"] = "30"
    language: Literal["pl", "en"] = "pl"
    theme: ChartTheme = Field(default_factory=ChartTheme)
    client: str = ""


class MarketIn(BaseModel):
    """Candles for the technical-analysis chart (chart_ta), ending at the recording's minute."""

    symbol: str = Field(min_length=1, max_length=40)
    name: str = Field(default="", max_length=200)
    coin_id: str = Field(default="", max_length=200, description="CoinGecko id (fallback for coins not on Binance)")
    end: str = Field(min_length=10, max_length=40, description="ISO time the chart ends at (recording time)")
    interval: Literal["5m", "15m", "1h", "4h", "1d"] = "1h"
    count: int = Field(default=72, ge=20, le=300)
    client: str = ""


class AssetPatch(BaseModel):
    name: str | None = None
    client: str | None = None
    tags: str | None = None


class AssetJobOut(BaseModel):
    """Either the asset right away (already in the library) or the job that will create it."""

    asset: AssetOut | None = None
    job: JobOut | None = None


class StorageArea(BaseModel):
    key: Literal["cache", "protected", "library", "environments", "models", "tools", "logs"]
    gb: float
    entries: int = 0


class StorageOut(BaseModel):
    data_dir: str
    limit_gb: float
    areas: list[StorageArea]
    disk: DiskInfo
    last_cleanup: dict[str, Any] | None = None


class CleanupRequest(BaseModel):
    everything: bool = Field(default=False, description="Usuń cały cache poza plikami używanymi przez rolki")


# -- AI ------------------------------------------------------------------------------------------
class SecretStatus(BaseModel):
    name: str
    label: str
    is_set: bool


class SecretIn(BaseModel):
    value: str = Field(min_length=8, max_length=500)


class AiCost(BaseModel):
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None = Field(description="None: nieznana cena modelu")
    cost_pln: float | None
    free: bool


class AiStatus(BaseModel):
    provider: str
    model: str
    month_spent_pln: float
    budget_pln: float
    secrets: list[SecretStatus]


# -- Clip Radar ------------------------------------------------------------------------------------
class RadarOptions(BaseModel):
    count: int = Field(default=5, ge=1, le=20, description="Ile rolek chcesz z tego nagrania")
    min_s: int = Field(default=20, ge=8, le=170)
    max_s: int = Field(default=60, ge=10, le=180)
    autopilot: bool = Field(default=False, description="Sam zrób rolki z najlepszych momentów")
    deliver: Literal["express", "resolve", "none"] = Field(
        default="express", description="Co zrobić z gotową rolką w autopilocie"
    )
    min_score: int = Field(default=60, ge=0, le=100)
    graphics: bool = Field(default=True, description="Autopilot dodaje i zatwierdza propozycje grafik")
    prefer_asr: bool = Field(default=False, description="Transkrypcja Whisperem zamiast napisów YouTube")
    watch: bool = Field(default=False, description="Gemini ogląda cały film z linku YouTube (wolniej, częściej zajęty)")
    judge: bool = Field(
        default=True, description="Gemini ogląda najlepsze fragmenty z linku YouTube i ocenia je (za darmo)"
    )


class RadarCreate(BaseModel):
    source: ReelSourceIn
    format_id: str | None = None
    title: str | None = None
    options: RadarOptions = RadarOptions()


class RadarMoment(BaseModel):
    id: str
    start_ms: int
    end_ms: int
    score: int
    ai_score: int | None = None
    local_score: int = 0
    title: str
    hook: str = ""
    reason: str = ""
    tags: list[str] = []
    text: str = ""
    # Gemini's verdict after watching the clip: score 0-100, hook/standalone/payoff/emotion/visual 0-10
    judge: dict[str, int] | None = None
    status: Literal["new", "accepted", "rejected"] = "new"
    reel_id: str | None = None


class RadarOut(BaseModel):
    id: str
    title: str
    status: Literal["scanning", "scanned", "ranking", "done", "failed"]
    source: dict[str, Any]
    format_id: str | None
    client: str
    options: RadarOptions
    scan: dict[str, Any]
    estimate: AiCost | None
    moments: list[RadarMoment]
    used_ai: bool
    error: str | None
    created_at: str | None


class RadarRankIn(BaseModel):
    confirm_cost: bool = Field(default=False, description="Akceptuję koszt płatnego AI")
    again: bool = Field(default=False, description="Policz od nowa zamiast brać wynik z cache")


# -- ReelOps@1: one language of changes (ADR 0007 §1) ----------------------------------------


class Anchor(BaseModel):
    """Where in the reel. One of: ``word`` (index in the reel's words, as numbered for the
    assistant), ``phrase`` (its n-th ``occurrence``), ``ms`` (reel time the user gave) or ``edge``."""

    word: int | None = Field(default=None, ge=0)
    phrase: str | None = Field(default=None, max_length=80)
    occurrence: int = Field(default=1, ge=1, le=50)
    ms: int | None = Field(default=None, ge=0)
    edge: Literal["start", "end"] | None = None


class OpTarget(BaseModel):
    """Which graphic: by ``id``, or the ``nth`` (1 = first, -1 = last) of a ``template`` (any if empty)."""

    id: str | None = None
    template: str | None = None
    nth: int = Field(default=-1, ge=-50, le=50)


class OpAddGraphic(BaseModel):
    op: Literal["add_graphic"]
    template: str = Field(pattern=r"^[a-z_]{2,40}$")
    params: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    at: Anchor = Field(default_factory=Anchor)
    duration_ms: int | None = Field(default=None, ge=200, le=120000)
    x: float | None = Field(default=None, ge=0, le=1)
    y: float | None = Field(default=None, ge=0, le=1)
    w: float | None = Field(default=None, gt=0.04, le=1.5)
    anim_in: AnimIn | None = None
    anim_out: AnimOut | None = None
    note: str = Field(default="", max_length=200)


class OpEditGraphic(BaseModel):
    op: Literal["edit_graphic"]
    target: OpTarget = Field(default_factory=OpTarget)
    params: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    at: Anchor | None = None
    duration_ms: int | None = Field(default=None, ge=200, le=120000)
    x: float | None = Field(default=None, ge=0, le=1)
    y: float | None = Field(default=None, ge=0, le=1)
    w: float | None = Field(default=None, gt=0.04, le=1.5)
    anim_in: AnimIn | None = None
    anim_out: AnimOut | None = None


class OpRemoveGraphic(BaseModel):
    op: Literal["remove_graphic"]
    target: OpTarget = Field(default_factory=OpTarget)


class OpCamera(BaseModel):
    op: Literal["camera"]
    kind: Literal["punch", "push"] = "punch"
    at: Anchor = Field(default_factory=Anchor)
    duration_ms: int | None = Field(default=None, ge=400, le=15000)
    zoom: float | None = Field(default=None, ge=1.0, le=2.5)
    target: Literal["speaker", "chart"] = "speaker"


class OpFx(BaseModel):
    """``flash``: a white or coloured flash (graphic). ``whip``/``zoom``: a transition on the
    nearest cut (within 1.5 s); ``glitch``/``shake``: a picture effect at the anchor (reel.fx)."""

    op: Literal["fx"]
    kind: Literal["flash", "whip", "zoom", "glitch", "shake"] = "flash"
    at: Anchor = Field(default_factory=Anchor)
    color: Literal["white", "accent", "up", "down"] = "white"
    strength: float = Field(default=1.0, ge=0.1, le=2.0)
    direction: Literal["left", "right"] = "left"


class OpCaption(BaseModel):
    op: Literal["caption"]
    at: Anchor = Field(default_factory=Anchor)
    words: int = Field(default=1, ge=1, le=12)
    emph: bool | None = True  # None = leave as is
    # underline / marker / circle / an emoji (after the last word); "" removes; None = leave as is
    decor: str | None = Field(default=None, max_length=16)


class OpRecipe(BaseModel):
    op: Literal["recipe"]
    recipe: str = Field(default="", max_length=60)


ReelOp = Annotated[
    OpAddGraphic | OpEditGraphic | OpRemoveGraphic | OpCamera | OpFx | OpCaption | OpRecipe,
    Field(discriminator="op"),
]


class ReelOps(BaseModel):
    """ReelOps@1: changes to a reel, applied by the core as a proposed change set."""

    version: Literal[1] = 1
    ops: list[ReelOp] = Field(min_length=1, max_length=40)
    summary: str = Field(default="", max_length=300)


class ChangeIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    source: Literal["parser", "ai", "director", "manual"] = "parser"
    ops: ReelOps


class ChangeOut(BaseModel):
    """A change set on the reel: proposals that are approved (A), rejected (X) or undone together."""

    id: str
    title: str
    source: str
    status: Literal["proposed", "approved", "rejected"]
    created_at: str
    items: int = 0
    summary: str = ""  # what was done, in words (parser or AI)
    notes: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class AssistIn(BaseModel):
    text: str = Field(min_length=2, max_length=600)
    mode: Literal["command", "director"] = "command"
    clock_ms: int | None = Field(default=None, ge=0, description="Miejsce odtwarzania (dla „tutaj”)")
    confirm_cost: bool = False


ReelOut.model_rebuild()
