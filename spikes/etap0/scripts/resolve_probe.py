"""StudioFlow Hub - Etap 0 - test API DaVinci Resolve (Studio).

Zasady bezpieczenstwa:
- Do istniejacych projektow uzytkownika tylko ODCZYT (wersja, lista presetow renderu).
- Wszystkie zapisy dzieja sie w NOWYM projekcie testowym "StudioFlow_Test_Etap0_<data>".
- Nazwy projektow uzytkownika nie trafiaja do wynikow.
- Wynik kazdego kroku jest zapisywany od razu do resolve_probe.json (przerwanie = czesciowe wyniki).

Uzycie:
  resolve_probe.py --connect-only --out DIR
  resolve_probe.py --out DIR --manifest media_manifest.json --render-dir DIR
"""

from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import json
import os
import platform
import re
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

RESULTS: dict = {}
OUT: Path | None = None
FILE_NAME = "resolve_probe.json"


# --------------------------------------------------------------------------- utils

def jsonable(value, depth: int = 0):
    """Convert Resolve API return values (incl. remote objects) into JSON-safe data."""
    if depth > 6:
        return "<za gleboko>"
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(k): jsonable(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(v, depth + 1) for v in value]
    return f"<obiekt {type(value).__name__}>"


def save() -> None:
    if OUT is None:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / (FILE_NAME + ".tmp")
    tmp.write_text(json.dumps(RESULTS, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(OUT / FILE_NAME)


def run(section: str, name: str, fn, record: bool = True):
    """Run one API probe, record ok/value/error/time, persist immediately."""
    entry: dict = {}
    t0 = time.perf_counter()
    value = None
    try:
        value = fn()
        entry["ok"] = True
        if record:
            entry["wartosc"] = jsonable(value)
    except Exception as exc:  # noqa: BLE001 - diagnostics must never stop the probe
        entry["ok"] = False
        entry["blad"] = f"{type(exc).__name__}: {exc}"
        entry["trace"] = traceback.format_exc(limit=3)
    entry["ms"] = round((time.perf_counter() - t0) * 1000, 1)
    RESULTS.setdefault(section, {})[name] = entry
    save()
    status = "OK " if entry["ok"] else "BLAD"
    print(f"  [{status}] {section}.{name} ({entry['ms']} ms)", flush=True)
    return value


def note(section: str, name: str, value) -> None:
    RESULTS.setdefault(section, {})[name] = jsonable(value)
    save()


def ask(question: str) -> str:
    try:
        answer = input(f"\n  >>> {question} [T/N/?]: ").strip().lower()
    except EOFError:
        return "brak"
    return {"t": "tak", "tak": "tak", "y": "tak", "n": "nie", "nie": "nie"}.get(answer, answer or "brak")


def parse_fps(value) -> float:
    match = re.search(r"\d+(\.\d+)?", str(value or ""))
    return float(match.group(0)) if match else 25.0


def frames_to_tc(frames: int, fps: float) -> str:
    nominal = int(round(fps))
    ff = frames % nominal
    total_seconds = frames // nominal
    return f"{total_seconds // 3600:02d}:{(total_seconds // 60) % 60:02d}:{total_seconds % 60:02d}:{ff:02d}"


def tc_to_frames(tc: str, fps: float) -> int:
    nominal = int(round(fps))
    h, m, s, f = (int(x) for x in re.split(r"[:;]", tc))
    return ((h * 3600 + m * 60 + s) * nominal) + f


# --------------------------------------------------------------------------- connect

def load_scripting_module():
    """Return (module, method) using the official helper first, then a direct DLL load."""
    api = os.environ.get("RESOLVE_SCRIPT_API") or os.path.expandvars(
        r"%PROGRAMDATA%\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting"
    )
    lib = os.environ.get("RESOLVE_SCRIPT_LIB") or r"C:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll"
    os.environ["RESOLVE_SCRIPT_API"] = api
    os.environ["RESOLVE_SCRIPT_LIB"] = lib
    modules_dir = os.path.join(api, "Modules")
    if modules_dir not in sys.path:
        sys.path.append(modules_dir)
    errors = []
    try:
        import DaVinciResolveScript as dvr  # type: ignore

        return dvr, "DaVinciResolveScript", errors
    except Exception as exc:  # noqa: BLE001
        errors.append(f"DaVinciResolveScript: {type(exc).__name__}: {exc}")
    try:
        loader = importlib.machinery.ExtensionFileLoader("fusionscript", lib)
        spec = importlib.util.spec_from_file_location("fusionscript", lib, loader=loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        return module, "fusionscript.dll (bezposrednio)", errors
    except Exception as exc:  # noqa: BLE001
        errors.append(f"fusionscript.dll: {type(exc).__name__}: {exc}")
    return None, None, errors


def connect():
    info = {
        "python": sys.version.split()[0],
        "arch": platform.architecture()[0],
        "import_ok": False,
        "connect_ok": False,
    }
    module, method, errors = load_scripting_module()
    info["metoda_importu"] = method
    if errors:
        info["bledy_importu"] = errors
    if module is None:
        info["error"] = "; ".join(errors)
        return None, info
    info["import_ok"] = True
    t0 = time.perf_counter()
    try:
        resolve = module.scriptapp("Resolve")
    except Exception as exc:  # noqa: BLE001
        resolve = None
        info["error"] = f"scriptapp: {type(exc).__name__}: {exc}"
    info["scriptapp_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    if resolve is None:
        info.setdefault("error", "scriptapp('Resolve') zwrocil None - Resolve nie dziala albo External scripting != Local")
        return None, info
    info["connect_ok"] = True
    try:
        info["product"] = resolve.GetProductName()
        info["version"] = resolve.GetVersionString()
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"GetProductName/GetVersionString: {exc}"
    return resolve, info


# --------------------------------------------------------------------------- probe sections

def probe_readonly(resolve):
    print("\n== Odczyt (bez zmian w Twoich projektach) ==", flush=True)
    run("info", "GetProductName", resolve.GetProductName)
    run("info", "GetVersionString", resolve.GetVersionString)
    run("info", "GetVersion", resolve.GetVersion)
    run("info", "GetCurrentPage", resolve.GetCurrentPage)
    pm = run("info", "GetProjectManager", resolve.GetProjectManager, record=False)
    if pm is None:
        return None, None
    run("info", "GetCurrentDatabase", lambda: {"DbType": (pm.GetCurrentDatabase() or {}).get("DbType")})
    run("info", "liczba_projektow_w_folderze", lambda: len(pm.GetProjectListInCurrentFolder() or []))
    project = run("info", "GetCurrentProject", pm.GetCurrentProject, record=False)
    original_name = None
    if project is not None:
        original_name = project.GetName()
        note("info", "biezacy_projekt_to_untitled", str(original_name).lower().startswith("untitled"))
        run("info", "liczba_timeline_w_biezacym", project.GetTimelineCount)
        run("render_odczyt", "GetRenderFormats", project.GetRenderFormats)
        run("render_odczyt", "GetRenderCodecs_mp4", lambda: project.GetRenderCodecs("mp4"))
        run("render_odczyt", "GetRenderCodecs_mov", lambda: project.GetRenderCodecs("mov"))
        run("render_odczyt", "GetRenderPresetList", project.GetRenderPresetList)

    # Latency of a trivial call (how "chatty" can the Bridge be).
    samples = []
    for _ in range(20):
        t0 = time.perf_counter()
        pm.GetCurrentProject()
        samples.append((time.perf_counter() - t0) * 1000)
    note("wydajnosc", "GetCurrentProject_ms", {"srednio": round(sum(samples) / len(samples), 2), "max": round(max(samples), 2)})
    return pm, original_name


def import_media(project, manifest):
    print("\n== Import mediow ==", flush=True)
    mp = project.GetMediaPool()
    root = mp.GetRootFolder()
    folder = run("media_pool", "AddSubFolder", lambda: mp.AddSubFolder(root, "SF_TEST"), record=False)
    if folder is not None:
        run("media_pool", "SetCurrentFolder", lambda: mp.SetCurrentFolder(folder))
    items = {}
    for entry in manifest:
        label, path, kind = entry["label"], entry["path"], entry["kind"]
        if kind == "proxy":
            continue
        result = run("import", label, lambda p=path: mp.ImportMedia([p]), record=False)
        imported = list(result or [])
        RESULTS["import"][label]["zaimportowano"] = len(imported)
        if imported:
            item = imported[0]
            items[label] = item
            props = run("import_wlasciwosci", label, item.GetClipProperty)
            if props is None:
                RESULTS["import"][label]["uwaga"] = "brak wlasciwosci"
        save()
    return mp, items


def probe_metadata(items):
    print("\n== Metadane i kolory klipow ==", flush=True)
    item = items.get("camera") or next((v for k, v in items.items() if k.startswith(("synth_", "yt_"))), None)
    if item is None:
        return
    run("metadane", "SetClipColor", lambda: item.SetClipColor("Orange"))
    run("metadane", "SetMetadata", lambda: item.SetMetadata({"Comments": "StudioFlow test ąęś"}))
    run("metadane", "GetMetadata_Comments", lambda: item.GetMetadata("Comments"))
    run("metadane", "SetThirdPartyMetadata", lambda: item.SetThirdPartyMetadata({"sf_id": "sf:test-123"}))
    run("metadane", "GetThirdPartyMetadata", lambda: item.GetThirdPartyMetadata())
    run("metadane", "AddMarker_na_klipie", lambda: item.AddMarker(5, "Green", "SF klip", "notatka", 1, "sf:clip-1"))


def build_timeline(project, mp, items, fps):
    print("\n== Budowanie timeline ==", flush=True)
    tl = run("timeline", "CreateEmptyTimeline", lambda: mp.CreateEmptyTimeline("SF_API_TEST"), record=False)
    if tl is None:
        return None
    run("timeline", "SetCurrentTimeline", lambda: project.SetCurrentTimeline(tl))
    run("timeline", "GetSetting_timeline", tl.GetSetting)
    run("timeline", "GetStartFrame", tl.GetStartFrame)
    run("timeline", "GetStartTimecode", tl.GetStartTimecode)
    length = int(fps * 2)
    video_items = [(k, v) for k, v in items.items() if k != "napisy_srt"]
    clip_infos = [{"mediaPoolItem": v, "startFrame": 0, "endFrame": length - 1} for _, v in video_items]
    appended = run("timeline", "AppendToTimeline_clipInfo", lambda: mp.AppendToTimeline(clip_infos), record=False)
    note("timeline", "AppendToTimeline_clipInfo_liczba", len(list(appended or [])))

    # Positioning a clip on a chosen track and frame (needed for B-roll / layouts).
    if video_items:
        target = tl.GetStartFrame() + length * (len(video_items) + 2)
        run("timeline", "AddTrack_video", lambda: tl.AddTrack("video"))
        placed = run(
            "timeline",
            "AppendToTimeline_recordFrame_track2",
            lambda: mp.AppendToTimeline([{
                "mediaPoolItem": video_items[0][1], "startFrame": 0, "endFrame": length - 1,
                "trackIndex": 2, "recordFrame": target, "mediaType": 1,
            }]),
            record=False,
        )
        placed = list(placed or [])
        if placed:
            run("timeline", "umieszczony_klip_GetStart", placed[0].GetStart)
            note("timeline", "oczekiwany_start", target)
    for kind in ("video", "audio", "subtitle"):
        run("timeline", f"GetTrackCount_{kind}", lambda k=kind: tl.GetTrackCount(k))
    return tl


def probe_markers(tl):
    print("\n== Markery ==", flush=True)
    run("markery", "AddMarker", lambda: tl.AddMarker(10, "Blue", "SF test", "notatka: zażółć gęślą jaźń", 5, "sf:test-1"))
    run("markery", "GetMarkers", tl.GetMarkers)
    run("markery", "GetMarkerByCustomData", lambda: tl.GetMarkerByCustomData("sf:test-1"))
    run("markery", "UpdateMarkerCustomData", lambda: tl.UpdateMarkerCustomData(10, "sf:test-2"))
    run("markery", "GetMarkerCustomData", lambda: tl.GetMarkerCustomData(10))
    run("markery", "AddMarker_kolor_Pink", lambda: tl.AddMarker(30, "Pink", "!short", "komenda testowa", 20, "sf:cmd-1"))


def probe_transform(tl):
    print("\n== Transformacje klipu (reframe) ==", flush=True)
    items = tl.GetItemListInTrack("video", 1) or []
    if not items:
        note("transformacje", "uwaga", "brak klipow na V1")
        return
    item = items[0]
    run("transformacje", "GetProperty_wszystkie", item.GetProperty)
    for key, value in (("ZoomX", 1.5), ("ZoomY", 1.5), ("Pan", 120.0), ("Tilt", -40.0), ("CropLeft", 50.0), ("CropRight", 50.0)):
        run("transformacje", f"SetProperty_{key}", lambda k=key, v=value: item.SetProperty(k, v))
        run("transformacje", f"GetProperty_{key}", lambda k=key: item.GetProperty(k))
    run("transformacje", "SetClipColor_timeline", lambda: item.SetClipColor("Orange"))
    run("transformacje", "GetFusionCompCount", item.GetFusionCompCount)


def probe_proxy(items, manifest):
    print("\n== Podpinanie proxy ==", flush=True)
    proxies = [e for e in manifest if e["kind"] == "proxy"]
    for entry in proxies:
        target = items.get(entry.get("for", ""))
        if target is None:
            continue
        run("proxy", "LinkProxyMedia", lambda t=target, p=entry["path"]: t.LinkProxyMedia(p))
        run("proxy", "wlasciwosci_po_podpieciu", lambda t=target: {k: v for k, v in (t.GetClipProperty() or {}).items() if "proxy" in k.lower()})
        run("proxy", "UnlinkProxyMedia", lambda t=target: t.UnlinkProxyMedia())
    if not proxies:
        note("proxy", "uwaga", "brak pliku proxy (krok z aparatem pominiety)")


def probe_subtitles(mp, items, tl):
    print("\n== Napisy (SRT) ==", flush=True)
    srt = items.get("napisy_srt")
    if srt is None:
        note("napisy", "uwaga", "SRT nie zostal zaimportowany")
        return
    run("napisy", "AppendToTimeline_srt", lambda: len(list(mp.AppendToTimeline([srt]) or [])))
    run("napisy", "GetTrackCount_subtitle", lambda: tl.GetTrackCount("subtitle"))
    run("napisy", "elementy_na_sciezce_napisow", lambda: len(tl.GetItemListInTrack("subtitle", 1) or []))


def probe_fusion_titles(resolve, project, mp, fps, count: int = 30):
    print(f"\n== Napisy Fusion Text+ ({count} szt., pomiar wydajnosci) ==", flush=True)
    run("fusion_titles", "OpenPage_edit", lambda: resolve.OpenPage("edit"))
    tl = run("fusion_titles", "CreateEmptyTimeline", lambda: mp.CreateEmptyTimeline("SF_TITLES_TEST"), record=False)
    if tl is None:
        return
    project.SetCurrentTimeline(tl)
    start = tc_to_frames(tl.GetStartTimecode() or "01:00:00:00", fps)
    insert_ms, text_ms, ok_insert, ok_text, errors = [], [], 0, 0, []
    for i in range(count):
        try:
            tl.SetCurrentTimecode(frames_to_tc(start + int(i * fps * 2), fps))
            t0 = time.perf_counter()
            item = tl.InsertFusionTitleIntoTimeline("Text+")
            insert_ms.append((time.perf_counter() - t0) * 1000)
            if item is None:
                errors.append(f"{i}: InsertFusionTitleIntoTimeline zwrocil None")
                continue
            ok_insert += 1
            t0 = time.perf_counter()
            comp = item.GetFusionCompByIndex(1)
            tool = comp.FindTool("Template") if comp else None
            if tool is None and comp:
                tools = comp.GetToolList(False, "TextPlus") or {}
                tool = next(iter(tools.values()), None)
            if tool is not None and tool.SetInput("StyledText", f"Napis {i + 1}: zażółć gęślą jaźń") is not False:
                ok_text += 1
            text_ms.append((time.perf_counter() - t0) * 1000)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{i}: {type(exc).__name__}: {exc}")
        if errors and len(errors) >= 5 and ok_insert == 0:
            break
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None  # noqa: E731
    note("fusion_titles", "wynik", {
        "proby": count, "wstawione": ok_insert, "tekst_ustawiony": ok_text,
        "sredni_ms_wstawienie": avg(insert_ms), "sredni_ms_ustawienie_tekstu": avg(text_ms),
        "laczny_czas_s": round((sum(insert_ms) + sum(text_ms)) / 1000, 1), "bledy": errors[:10],
    })


def probe_export_import(resolve, project, mp, tl, out: Path):
    print("\n== Eksport / import timeline (OTIO, FCPXML, EDL...) ==", flush=True)
    if tl is None:
        return
    project.SetCurrentTimeline(tl)
    export_dir = out / "eksport_timeline"
    export_dir.mkdir(parents=True, exist_ok=True)
    original_counts = {k: tl.GetTrackCount(k) for k in ("video", "audio", "subtitle")}
    original_items = sum(len(tl.GetItemListInTrack("video", i) or []) for i in range(1, (original_counts["video"] or 0) + 1))
    note("eksport", "oryginal", {"sciezki": original_counts, "klipy_video": original_items})
    formats = [
        ("EXPORT_OTIO", "otio", None), ("EXPORT_FCPXML_1_10", "fcpxml", None), ("EXPORT_FCPXML_1_9", "fcpxml", None),
        ("EXPORT_FCPXML_1_8", "fcpxml", None), ("EXPORT_FCP_7_XML", "xml", None), ("EXPORT_EDL", "edl", "EXPORT_NONE"),
        ("EXPORT_DRT", "drt", None), ("EXPORT_TEXT_CSV", "csv", None),
    ]
    for const_name, ext, sub_name in formats:
        const = getattr(resolve, const_name, None)
        if const is None:
            note("eksport", const_name, {"stala_istnieje": False})
            continue
        path = export_dir / f"SF_API_TEST_{const_name}.{ext}"
        if sub_name:
            sub = getattr(resolve, sub_name, None)
            ok = run("eksport", const_name, lambda c=const, p=path, s=sub: tl.Export(str(p), c, s))
        else:
            ok = run("eksport", const_name, lambda c=const, p=path: tl.Export(str(p), c))
        RESULTS["eksport"][const_name]["rozmiar_b"] = path.stat().st_size if path.exists() else 0
        save()
        if ok and path.exists() and ext in ("otio", "fcpxml", "xml"):
            new_tl = run(
                "import_roundtrip", const_name,
                lambda p=path, n=f"SF_RT_{const_name}": mp.ImportTimelineFromFile(str(p), {"timelineName": n, "importSourceClips": False}),
                record=False,
            )
            if new_tl is not None:
                counts = {k: new_tl.GetTrackCount(k) for k in ("video", "audio", "subtitle")}
                vids = sum(len(new_tl.GetItemListInTrack("video", i) or []) for i in range(1, (counts["video"] or 0) + 1))
                markers = len(new_tl.GetMarkers() or {})
                RESULTS["import_roundtrip"][const_name]["po_imporcie"] = {"sciezki": counts, "klipy_video": vids, "markery": markers}
                save()


def probe_render(project, tl, render_dir: Path):
    print("\n== Krotki render testowy (2 s) ==", flush=True)
    if tl is None:
        return
    project.SetCurrentTimeline(tl)
    codecs = run("render", "GetRenderCodecs_mp4", lambda: project.GetRenderCodecs("mp4")) or {}
    chosen = None
    for desc, codec in codecs.items():
        if "nvidia" in str(desc).lower() and "264" in str(desc):
            chosen = codec
            break
    if chosen is None:
        chosen = next((c for d, c in codecs.items() if "264" in str(d)), None)
    note("render", "wybrany_kodek", chosen)
    if chosen is None:
        return
    run("render", "SetCurrentRenderFormatAndCodec", lambda: project.SetCurrentRenderFormatAndCodec("mp4", chosen))
    start = tl.GetStartFrame()
    render_dir.mkdir(parents=True, exist_ok=True)
    run("render", "SetRenderSettings", lambda: project.SetRenderSettings({
        "TargetDir": str(render_dir), "CustomName": "sf_render_test", "MarkIn": start, "MarkOut": start + 49,
    }))
    job = run("render", "AddRenderJob", project.AddRenderJob)
    if not job:
        return
    run("render", "StartRendering", lambda: project.StartRendering(job))
    t0 = time.perf_counter()
    while project.IsRenderingInProgress() and time.perf_counter() - t0 < 180:
        time.sleep(0.5)
    note("render", "czas_renderu_s", round(time.perf_counter() - t0, 1))
    run("render", "GetRenderJobStatus", lambda: project.GetRenderJobStatus(job))
    run("render", "DeleteRenderJob", lambda: project.DeleteRenderJob(job))


def probe_playback(resolve, project, mp, items):
    print("\n== Plynnosc odtwarzania (Twoja ocena) ==", flush=True)
    candidates = [("camera", "plik z aparatu (4:2:2?)"), ("yt_av1_aac_mp4", "fragment YouTube AV1"), ("yt_najlepszy", "fragment YouTube (najlepszy format)")]
    for label, desc in candidates:
        item = items.get(label)
        if item is None:
            continue
        tl = run("odtwarzanie", f"timeline_{label}", lambda i=item, l=label: mp.CreateTimelineFromClips(f"SF_PLAY_{l}", [i]), record=False)
        if tl is None:
            continue
        project.SetCurrentTimeline(tl)
        resolve.OpenPage("edit")
        print(f"\n  W Resolve otworzyl sie timeline 'SF_PLAY_{label}' ({desc}).")
        print("  Odtworz go (spacja) przez ok. 15-20 s. Proxy WYLACZONE (Playback > Use Proxy Media - odznaczone).")
        answer = ask("Czy odtwarzanie jest plynne, bez zacinania?")
        note("odtwarzanie", label, {"plynne": answer})


# --------------------------------------------------------------------------- main

def main() -> int:
    global OUT
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--connect-only", action="store_true")
    parser.add_argument("--manifest")
    parser.add_argument("--render-dir")
    parser.add_argument("--titles", type=int, default=30)
    args = parser.parse_args()

    out = Path(args.out)
    resolve, info = connect()
    if args.connect_only:
        out.mkdir(parents=True, exist_ok=True)
        (out / f"08_resolve_polaczenie_py{info['python']}.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        print("SFJSON:" + json.dumps(info, ensure_ascii=False), flush=True)
        return 0 if info["connect_ok"] else 2

    OUT = out
    RESULTS["polaczenie"] = info
    RESULTS["start"] = datetime.now().isoformat(timespec="seconds")
    save()
    if resolve is None:
        print("  Brak polaczenia z Resolve.", flush=True)
        return 2

    pm, original_name = probe_readonly(resolve)
    if pm is None:
        return 3

    print("\n  Teraz test utworzy OSOBNY projekt testowy i bedzie w nim pracowal.")
    print("  Twoj biezacy projekt zostanie przelaczony - ZAPISZ prace w Resolve (Ctrl+S), jesli jeszcze tego nie zrobiles.")
    if ask("Kontynuowac?") != "tak":
        note("info", "testy_zapisu", "pominiete przez uzytkownika")
        return 0

    name = "StudioFlow_Test_Etap0_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    project = run("projekt", "CreateProject", lambda: pm.CreateProject(name), record=False)
    if project is None:
        return 4
    note("projekt", "nazwa_testowa", name)
    run("projekt", "GetSetting_wszystkie", project.GetSetting)
    fps = parse_fps(project.GetSetting("timelineFrameRate"))
    note("projekt", "fps", fps)

    manifest = []
    if args.manifest and Path(args.manifest).exists():
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8-sig")).get("items", [])
    note("projekt", "pliki_do_testu", [m["label"] for m in manifest])

    mp, items = import_media(project, manifest)
    probe_metadata(items)
    tl = build_timeline(project, mp, items, fps)
    if tl is not None:
        probe_markers(tl)
        probe_transform(tl)
        probe_subtitles(mp, items, tl)
    probe_proxy(items, manifest)
    probe_fusion_titles(resolve, project, mp, fps, args.titles)
    probe_export_import(resolve, project, mp, tl, out)
    if args.render_dir:
        probe_render(project, tl, Path(args.render_dir))
    probe_playback(resolve, project, mp, items)

    run("projekt", "SaveProject", pm.SaveProject)
    if original_name and not str(original_name).lower().startswith("untitled"):
        run("projekt", "powrot_do_poprzedniego_projektu", lambda: bool(pm.LoadProject(original_name)))
    RESULTS["koniec"] = datetime.now().isoformat(timespec="seconds")
    save()
    print(f"\n  Test Resolve zakonczony. Projekt testowy '{name}' mozna pozniej usunac w Project Managerze.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
