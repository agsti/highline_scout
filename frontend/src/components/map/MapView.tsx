import L from "leaflet";
import { Loader2 } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { captureMapSettled } from "@/lib/analytics";
import { cn } from "@/lib/utils";
import type { CollectionPath } from "@/lib/mapPath";
import type { MapViewState } from "@/lib/geo";
import { useI18n } from "@/lib/i18n";
import type {
  CollectionItem,
  RestrictionAreaMode,
  RestrictionFeatureCollection,
  RestrictionLayerMeta,
} from "@/types/highliner";
import { MapContextMenu, type ContextMenuPoint } from "./MapContextMenu";
import { PlaceSearch } from "./PlaceSearch";
import { zonePopupHtml } from "./popups";
import { useAnchorLayer } from "./useAnchorLayer";
import { useCollectionMap } from "./useCollectionMap";
import { useLeafletMap } from "./useLeafletMap";
import { useRestrictionLayer } from "./useRestrictionLayer";
import { useZoneDensityLayer } from "./useZoneDensityLayer";
import { ZoomControls } from "./ZoomControls";

const GEOAPIFY_KEY =
  document.querySelector<HTMLMetaElement>('meta[name="highliner-geoapify-key"]')?.content.trim()
  || import.meta.env.VITE_GEOAPIFY_API_KEY?.trim();
const MOBILE_QUERY = "(max-width: 767px)";

interface MapViewProps {
  minLen: number;
  maxLen: number;
  minExposure: number;
  country?: string;
  countryBounds?: [number, number, number, number];
  locationView?: MapViewState;
  selectedCollectionZone?: CollectionItem["zone"];
  viewingCollection?: boolean;
  collectionPath?: CollectionPath;
  onNavigateCollection?: (path: CollectionPath) => void;
  discoverOpen?: boolean;
  discoverPeek?: boolean;
  desktopFilters?: ReactNode;
  onFindMe?: () => void;
  locating?: boolean;
  showAnchors: boolean;
  restrictionAreaMode: RestrictionAreaMode;
  enabledRestrictions: string[];
  restrictionLayers: RestrictionLayerMeta[];
  onViewportChange: (map: L.Map) => void;
  onMapStatus?: (status: string) => void;
  onAnchorStatus?: (status: string) => void;
  onRestrictionStatus?: (status: string) => void;
  onError?: (message: string) => void;
  onViewStateChange?: (view: MapViewState) => void;
  onDensityModeChange?: (dense: boolean) => void;
}

export function MapView({
  minLen,
  maxLen,
  minExposure,
  country = "spain",
  countryBounds,
  locationView,
  selectedCollectionZone,
  viewingCollection = false,
  collectionPath,
  onNavigateCollection,
  discoverOpen = false,
  discoverPeek = false,
  desktopFilters,
  onFindMe,
  locating,
  showAnchors,
  restrictionAreaMode,
  enabledRestrictions,
  restrictionLayers,
  onViewportChange,
  onMapStatus,
  onAnchorStatus,
  onRestrictionStatus,
  onError,
  onViewStateChange,
  onDensityModeChange,
}: MapViewProps) {
  const { lang, t } = useI18n();
  const [mapElement, setMapElement] = useState<HTMLDivElement | null>(null);
  const mapForContextRef = useRef<L.Map | null>(null);
  const searchMarker = useRef<L.CircleMarker | null>(null);
  const keepContextMenuForMoveRef = useRef(false);
  const [contextMenu, setContextMenu] = useState<ContextMenuPoint | null>(null);
  const [restrictionFeatures, setRestrictionFeatures] = useState<RestrictionFeatureCollection>({
    type: "FeatureCollection",
    features: [],
  });

  const setMapElementRef = useCallback((element: HTMLDivElement | null) => {
    setMapElement(element);
  }, []);

  const handleViewportChange = useCallback((map: L.Map) => {
    mapForContextRef.current = map;
    if (keepContextMenuForMoveRef.current) {
      keepContextMenuForMoveRef.current = false;
    } else {
      setContextMenu(null);
    }
    onViewportChange(map);
  }, [onViewportChange]);

  function isMobileViewport() {
    return typeof window.matchMedia === "function" && window.matchMedia(MOBILE_QUERY).matches;
  }

  const setContextMenuFromLeafletEvent = useCallback((event: L.LeafletMouseEvent) => {
    const map = mapForContextRef.current;
    if (!map) return;
    const { lat, lng } = event.latlng;
    const mobile = isMobileViewport();
    setContextMenu({
      lat,
      lng,
      zoom: map.getZoom(),
      x: event.containerPoint.x,
      y: event.containerPoint.y,
    });
    if (mobile) {
      keepContextMenuForMoveRef.current = true;
      map.panTo([lat, lng], { animate: true });
    }
  }, []);

  const onMapSettled = useCallback((map: L.Map) => {
    const center = map.getCenter();
    captureMapSettled(map.getZoom(), center.lat, center.lng);
  }, []);

  const { mapRef, viewportRevision } = useLeafletMap({
    element: mapElement,
    t,
    lang,
    countryBounds,
    viewingCollection,
    locationView,
    onViewportChange: handleViewportChange,
    onViewStateChange,
    onMapSettled,
    onContextMenu: setContextMenuFromLeafletEvent,
  });

  useCollectionMap({
    mapRef,
    mapElement,
    country,
    path: collectionPath,
    exclusion: restrictionAreaMode === "exclude" ? enabledRestrictions.join(",") : "",
    onNavigate: onNavigateCollection,
  });

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !selectedCollectionZone) return;
    const footprint = L.geoJSON(selectedCollectionZone, {
      pane: "markerPane",
      bubblingMouseEvents: false,
      style: { color: "#7c2d12", weight: 4, fillColor: "#fbbf24", fillOpacity: 0.3 },
    }).addTo(map);
    const [lng, lat] = selectedCollectionZone.properties.center;
    footprint.bindPopup(zonePopupHtml(selectedCollectionZone.properties, t)).openPopup([lat, lng]);
    const related = selectedCollectionZone.properties.related_features;
    const context = related?.features.length ? L.geoJSON(related, {
      pane: "markerPane",
      interactive: false,
      style: { color: "#0369a1", weight: 5, opacity: 0.9 },
      pointToLayer: (feature, latlng) => L.circleMarker(latlng, {
        radius: feature.properties.kind === "bathing_site" ? 8 : 5,
        interactive: false,
        weight: 2, color: "#ffffff", fillColor: "#0369a1", fillOpacity: 1,
      }),
    }).addTo(map) : undefined;
    return () => {
      footprint.remove();
      context?.remove();
    };
  }, [mapElement, mapRef, selectedCollectionZone, t]);

  const getSearchCenter = useCallback(() => mapRef.current?.getCenter(), [mapRef]);

  function selectPlace(point: [number, number]) {
    const map = mapRef.current;
    if (!map) return;
    searchMarker.current?.remove();
    searchMarker.current = L.circleMarker(point, {
      pane: "markerPane",
      radius: 8,
      color: "#fff",
      weight: 2,
      fillColor: "#c02638",
      fillOpacity: 1,
      interactive: false,
      attribution: '<a href="https://www.geoapify.com/">Geoapify</a>',
    }).addTo(map);
    map.setView(point, Math.max(14, map.getZoom()));
  }

  const { isLoading } = useZoneDensityLayer({
    mapRef,
    viewportRevision,
    country,
    minLen,
    maxLen,
    minExposure,
    lang,
    t,
    restrictionAreaMode,
    enabledRestrictions,
    restrictionFeatures,
    viewingCollection,
    selectedCollectionZone,
    onMapStatus,
    onError,
    onDensityModeChange,
  });

  useAnchorLayer({
    mapRef,
    viewportRevision,
    country,
    showAnchors,
    t,
    restrictionAreaMode,
    restrictionFeatures,
    onAnchorStatus,
    onError,
  });

  useRestrictionLayer({
    mapRef,
    viewportRevision,
    country,
    enabledRestrictions,
    restrictionLayers,
    t,
    onFeaturesChange: setRestrictionFeatures,
    onRestrictionStatus,
    onError,
  });

  useEffect(() => {
    const timeout = window.setTimeout(() => mapRef.current?.invalidateSize(), 250);
    return () => window.clearTimeout(timeout);
  });

  return (
    <div className="relative h-full w-full">
      <div ref={setMapElementRef} className="h-full w-full" />
      <div className={cn(
        "pointer-events-none absolute inset-x-3 top-[78px] z-[1001] max-w-sm flex-col gap-2 md:left-4 md:right-auto md:top-[76px] md:z-[1000] md:flex md:w-[296px]",
        discoverOpen && !viewingCollection && !discoverPeek ? "hidden" : "flex",
      )}>
        {GEOAPIFY_KEY && (
          <PlaceSearch apiKey={GEOAPIFY_KEY} getCenter={getSearchCenter} onSelect={selectPlace} />
        )}
        {desktopFilters}
      </div>
      {isLoading ? (
        <div
          data-testid="map-spinner"
          role="status"
          aria-live="polite"
          className="pointer-events-none absolute inset-0 z-[1100] flex items-center justify-center"
        >
          <div className="rounded-full bg-background/85 p-3 shadow-lg backdrop-blur">
            <Loader2 className="h-8 w-8 animate-spin text-primary" aria-hidden="true" />
            <span className="sr-only">{t("searching")}</span>
          </div>
        </div>
      ) : null}
      <MapContextMenu point={contextMenu} t={t} onDismiss={() => setContextMenu(null)} />
      <ZoomControls
        belowPlaceSearch={Boolean(GEOAPIFY_KEY)}
        hiddenOnMobile={discoverOpen && !viewingCollection && !discoverPeek}
        onFindMe={onFindMe}
        locating={locating}
        onZoomIn={() => mapRef.current?.zoomIn()}
        onZoomOut={() => mapRef.current?.zoomOut()}
      />
    </div>
  );
}
