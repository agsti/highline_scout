import L from "leaflet";
import { useEffect, useRef, useState } from "react";
import type { useI18n } from "@/lib/i18n";
import { initialViewFromSearch, type MapViewState } from "@/lib/geo";
import type { Lang } from "@/lib/i18n/strings";

const DEFAULT_VIEW: MapViewState = { center: [40.4637, -3.7492], zoom: 6 };

type T = ReturnType<typeof useI18n>["t"];

export interface LeafletMapState {
  mapRef: React.MutableRefObject<L.Map | null>;
  viewportRevision: number;
}

export function useLeafletMap(options: {
  element: HTMLElement | null;
  t: T;
  lang: Lang;
  countryBounds?: [number, number, number, number];
  viewingCollection?: boolean;
  locationView?: MapViewState;
  onViewportChange: (map: L.Map) => void;
  onViewStateChange?: (view: MapViewState) => void;
  onMapSettled: (map: L.Map) => void;
  onContextMenu: (event: L.LeafletMouseEvent) => void;
}): LeafletMapState {
  const mapRef = useRef<L.Map | null>(null);
  const locationMarkerRef = useRef<L.Marker | null>(null);
  const callbacksRef = useRef(options);
  const fittedCountryBoundsRef = useRef<string>();
  const [viewportRevision, setViewportRevision] = useState(0);

  callbacksRef.current = options;

  useEffect(() => {
    if (!options.element || mapRef.current) return;

    const view = initialViewFromSearch(window.location.search) ?? DEFAULT_VIEW;
    const map = L.map(options.element, { zoomControl: false }).setView(view.center, view.zoom);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "(c) OpenStreetMap",
    }).addTo(map);
    map.createPane("restrictions");
    const pane = map.getPane("restrictions");
    if (pane) pane.style.zIndex = "350";

    map.on("moveend", () => {
      const callbacks = callbacksRef.current;
      callbacks.onViewportChange(map);
      const center = map.getCenter();
      callbacks.onViewStateChange?.({ center: [center.lat, center.lng], zoom: map.getZoom() });
      callbacks.onMapSettled(map);
      setViewportRevision((revision) => revision + 1);
    });
    map.on("contextmenu", (event) => callbacksRef.current.onContextMenu(event));

    mapRef.current = map;
    callbacksRef.current.onViewportChange(map);
    const center = map.getCenter();
    callbacksRef.current.onViewStateChange?.({ center: [center.lat, center.lng], zoom: map.getZoom() });

    return () => {
      map.remove();
      locationMarkerRef.current = null;
      mapRef.current = null;
    };
  }, [options.element]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const view = options.locationView;
    if (view) {
      map.setView(view.center, view.zoom, { animate: false });
      return;
    }
    const bounds = options.countryBounds;
    if (!bounds) return;
    const boundsKey = bounds.join(",");
    if (options.viewingCollection || initialViewFromSearch(window.location.search)) {
      fittedCountryBoundsRef.current = boundsKey;
      return;
    }
    if (fittedCountryBoundsRef.current === boundsKey) return;
    fittedCountryBoundsRef.current = boundsKey;
    map.fitBounds([[bounds[1], bounds[0]], [bounds[3], bounds[2]]]);
  }, [options.countryBounds, options.element, options.locationView, options.viewingCollection]);

  useEffect(() => {
    const map = mapRef.current;
    const view = options.locationView;
    if (!map || !view) return;

    const marker = locationMarkerRef.current;
    if (marker) {
      marker.setLatLng(view.center);
      return;
    }

    locationMarkerRef.current = L.marker(view.center, {
      icon: L.divIcon({
        className: "rounded-full border-2 border-white bg-blue-600 shadow-md",
        iconSize: [16, 16],
      }),
      interactive: false,
      keyboard: false,
    }).addTo(map);
  }, [options.element, options.locationView]);

  useEffect(() => {
    const icon = locationMarkerRef.current?.getElement();
    icon?.setAttribute("role", "img");
    icon?.setAttribute("aria-label", options.t("yourLocation"));
  }, [options.element, options.locationView, options.t]);

  return { mapRef, viewportRevision };
}
