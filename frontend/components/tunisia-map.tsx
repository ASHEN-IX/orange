"use client";
import { useEffect, useRef, useState } from "react";
import maplibregl, {
  type Map as MapInstance,
  type GeoJSONSource,
  type MapGeoJSONFeature,
} from "maplibre-gl";
import type { FeatureCollection } from "geojson";
import type { Region } from "@/lib/contracts";
import { layers, metric, normalizeRegion, type Layer } from "@/lib/geography";
import { useDashboard } from "@/lib/dashboard-context";

type Props = {
  regions: Region[];
  selected?: string;
  onSelect?: (name: string) => void;
  compact?: boolean;
};
export default function TunisiaMap({
  regions,
  selected,
  onSelect,
  compact = false,
}: Props) {
  const div = useRef<HTMLDivElement>(null);
  const map = useRef<MapInstance | null>(null);
  const data = useRef<FeatureCollection | null>(null);
  const callback = useRef(onSelect);
  const lastSelected = useRef(selected);
  callback.current = onSelect;
  const { theme } = useDashboard();
  const [layer, setLayer] = useState<Layer>("degraded");
  const [threeD, setThreeD] = useState(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const reducedMotion = () =>
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  useEffect(() => {
    if (!div.current) return;
    let cancelled = false;
    let instance: MapInstance | undefined;
    setReady(false);
    setError("");
    try {
      instance = new maplibregl.Map({
        container: div.current,
        style: {
          version: 8,
          sources: {},
          layers: [
            {
              id: "background",
              type: "background",
              paint: { "background-color": "#101416" },
            },
          ],
        },
        center: [9.6, 34.2],
        zoom: compact ? 4.9 : 5.5,
        attributionControl: false,
        canvasContextAttributes: { preserveDrawingBuffer: true },
      });
      map.current = instance;
      instance.addControl(
        new maplibregl.NavigationControl({ visualizePitch: true }),
        "top-right",
      );
      instance.on("error", (e) => {
        if (!cancelled)
          setError(`Map rendering unavailable: ${e.error.message}`);
      });
      instance.on("load", async () => {
        try {
          const r = await fetch(
            "/geo/geoBoundaries-TUN-ADM1_simplified.geojson",
          );
          if (!r.ok) throw Error("Boundary request failed");
          const geo: FeatureCollection = await r.json();
          if (cancelled) return;
          if (
            geo.features.length !== 24 ||
            new Set(
              geo.features.map((f) => normalizeRegion(f.properties?.shapeName)),
            ).size !== 24
          )
            throw Error("Expected 24 unique governorates");
          data.current = geo;
          instance!.addSource("governorates", { type: "geojson", data: geo });
          instance!.addLayer({
            id: "polygons",
            type: "fill-extrusion",
            source: "governorates",
            paint: {
              "fill-extrusion-color": [
                "case",
                ["==", ["get", "metric"], null],
                "#42494c",
                [
                  "step",
                  ["coalesce", ["get", "metric"], 0],
                  "#57412f",
                  10,
                  "#97501a",
                  20,
                  "#ce6412",
                  35,
                  "#ff7900",
                ],
              ],
              "fill-extrusion-height": 0,
              "fill-extrusion-opacity": 0.95,
            },
          });
          instance!.addLayer({
            id: "borders",
            type: "line",
            source: "governorates",
            paint: { "line-color": "#ba9a80", "line-width": 0.7 },
          });
          instance!.addLayer({
            id: "selection",
            type: "line",
            source: "governorates",
            filter: ["==", ["get", "apiName"], ""],
            paint: { "line-color": "#fff3df", "line-width": 2.4 },
          });
          const popup = new maplibregl.Popup({
            closeButton: false,
            closeOnClick: false,
          });
          instance!.on("mousemove", "polygons", (e) => {
            instance!.getCanvas().style.cursor = "pointer";
            const p = e.features?.[0]?.properties;
            if (p) {
              const el = document.createElement("div");
              el.textContent = `${p.apiName ?? p.shapeName} · ${p.metric == null ? "Unavailable" : Number(p.metric).toFixed(1) + "%"}`;
              popup.setLngLat(e.lngLat).setDOMContent(el).addTo(instance!);
            }
          });
          instance!.on("mouseleave", "polygons", () => {
            instance!.getCanvas().style.cursor = "";
            popup.remove();
          });
          instance!.on("click", "polygons", (e) => {
            const f = e.features?.[0] as MapGeoJSONFeature | undefined;
            if (f?.properties?.apiName)
              callback.current?.(f.properties.apiName);
          });
          instance!.fitBounds(
            [
              [7.45, 30.2],
              [11.65, 37.6],
            ],
            { padding: compact ? 20 : 36, duration: 0 },
          );
          setReady(true);
        } catch (e) {
          if (!cancelled)
            setError(
              e instanceof Error ? e.message : "Boundary loading failed",
            );
        }
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "WebGL unavailable");
    }
    return () => {
      cancelled = true;
      instance?.remove();
      map.current = null;
    };
  }, [compact, attempt]);
  useEffect(() => {
    const m = map.current;
    if (!ready || !m || !data.current || !m.getSource("governorates")) return;
    const geo = {
      ...data.current,
      features: data.current.features.map((f) => {
        const r = regions.find(
          (r) =>
            normalizeRegion(r.governorate) ===
            normalizeRegion(f.properties?.shapeName),
        );
        return {
          ...f,
          properties: {
            ...f.properties,
            apiName: r?.governorate ?? f.properties?.shapeName,
            metric: metric(r, layer),
          },
        };
      }),
    };
    (m.getSource("governorates") as GeoJSONSource).setData(geo);
    m.setPaintProperty(
      "polygons",
      "fill-extrusion-height",
      threeD ? ["*", ["coalesce", ["get", "metric"], 0], 600] : 0,
    );
    m.setPaintProperty(
      "background",
      "background-color",
      theme === "dark" ? "#101416" : "#e6ebed",
    );
    m.setFilter("selection", ["==", ["get", "apiName"], selected ?? ""]);
  }, [ready, regions, layer, threeD, selected, theme]);
  useEffect(() => {
    const m = map.current;
    if (ready && m && m.getSource("governorates"))
      m.easeTo({ pitch: threeD ? 48 : 0, duration: reducedMotion() ? 0 : 600 });
  }, [ready, threeD]);
  useEffect(() => {
    const m = map.current;
    if (
      selected === lastSelected.current ||
      !m ||
      !ready ||
      !selected ||
      !data.current ||
      !m.getSource("governorates")
    )
      return;
    lastSelected.current = selected;
    const f = data.current.features.find(
      (f) =>
        normalizeRegion(f.properties?.shapeName) === normalizeRegion(selected),
    );
    if (f) {
      const coords = (f.geometry as { coordinates: unknown }).coordinates;
      const bounds = new maplibregl.LngLatBounds();
      const visit = (v: unknown) => {
        if (Array.isArray(v)) {
          if (typeof v[0] === "number") bounds.extend(v as [number, number]);
          else v.forEach(visit);
        }
      };
      visit(coords);
      m.fitBounds(bounds, {
        padding: 70,
        maxZoom: 8,
        duration: reducedMotion() ? 0 : 700,
      });
    }
  }, [selected, ready]);
  return (
    <>
      <div className="map-toolbar">
        <select
          aria-label="Map metric"
          value={layer}
          onChange={(e) => setLayer(e.target.value as Layer)}
        >
          {Object.entries(layers).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <button aria-pressed={!threeD} onClick={() => setThreeD(false)}>
          2D
        </button>
        <button
          aria-pressed={threeD}
          className={threeD ? "primary" : ""}
          onClick={() => setThreeD(true)}
        >
          3D
        </button>
        <button
          onClick={() => {
            setThreeD(false);
            map.current?.fitBounds(
              [
                [7.45, 30.2],
                [11.65, 37.6],
              ],
              {
                padding: 36,
                pitch: 0,
                bearing: 0,
                duration: 0,
              },
            );
          }}
        >
          Reset view
        </button>
      </div>
      <div className="map-canvas" style={compact ? { height: 370 } : undefined}>
        <div
          ref={div}
          style={{ position: "absolute", inset: 0 }}
          role="img"
          aria-label={`Tunisia: 24 governorates, ${layers[layer]}, ${threeD ? "3D" : "2D"}`}
        />
        {error ? (
          <div
            className="state"
            style={{ position: "absolute", inset: 0 }}
            role="alert"
          >
            <p>{error}</p>
            <button onClick={() => setAttempt((a) => a + 1)}>Retry map</button>
          </div>
        ) : (
          !ready && <div className="empty">Loading local boundaries…</div>
        )}
      </div>
      <div className="legend">
        {[
          ["#57412f", "<10"],
          ["#97501a", "10–<20"],
          ["#ce6412", "20–<35"],
          ["#ff7900", "≥35"],
          ["#42494c", "Unavailable"],
        ].map(([color, label]) => (
          <span key={label}>
            <i style={{ background: color }} />
            {label}
            {label !== "Unavailable"
              ? layer === "complaints"
                ? "/100"
                : "%"
              : ""}
          </span>
        ))}
      </div>
      <div className="map-credit">
        <a
          href="https://www.geoboundaries.org/"
          target="_blank"
          rel="noreferrer"
        >
          geoBoundaries
        </a>{" "}
        · OpenStreetMap / Wambacher · ODbL 1.0 · TUN ADM1, 2017. Height =
        selected metric, not terrain.
        <br />
        QoS/QoE layers show deficits (100 − score). Complaint rate may exceed
        100.
      </div>
    </>
  );
}
