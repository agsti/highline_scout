import L from "leaflet";
import { type RefObject, useEffect, useMemo, useState } from "react";
import { fetchCollectionMap } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { CollectionPath } from "@/lib/mapPath";
import type { CollectionMapPoints } from "@/types/highliner";

interface CollectionMapOptions {
  mapRef: RefObject<L.Map | null>;
  mapElement: HTMLElement | null;
  country: string;
  path?: CollectionPath;
  exclusion: string;
  onNavigate?: (path: CollectionPath) => void;
}

export function useCollectionMap({
  mapRef, mapElement, country, path, exclusion, onNavigate,
}: CollectionMapOptions) {
  const { t } = useI18n();
  const kind = path?.kind;
  const region = path?.region;
  const itemId = path?.itemId;
  const key = JSON.stringify([country, kind, region]);
  const [loaded, setLoaded] = useState<{ key: string; points: CollectionMapPoints }>();
  const points = loaded?.key === key ? loaded.points : undefined;

  useEffect(() => {
    if (!kind || !region) return;
    const controller = new AbortController();
    fetchCollectionMap(country, { kind, region }, controller.signal).then(
      (points) => {
        if (!controller.signal.aborted) setLoaded({ key, points });
      },
      () => undefined,
    );
    return () => controller.abort();
  }, [country, kind, region, key]);

  const visible = useMemo(() => {
    const excluded = new Set(exclusion.split(","));
    return points?.features.filter(({ properties }) =>
      !properties.restriction_layers.some((layer) => excluded.has(layer)),
    );
  }, [points, exclusion]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !kind || !region || !visible?.length || !onNavigate) return;
    const icon = L.divIcon({
      className: "rounded-full border-2 border-white bg-primary shadow-md",
      iconSize: [16, 16],
    });
    const markers = L.layerGroup(visible.map(({ geometry, properties }) => {
      const [lng, lat] = geometry.coordinates;
      return L.marker([lat, lng], {
        icon,
        title: t("collectionZone", { position: properties.position }),
        bubblingMouseEvents: false,
      }).on("click", () => onNavigate({ kind, region, itemId: properties.id }));
    })).addTo(map);
    return () => { markers.remove(); };
  }, [mapElement, mapRef, kind, region, visible, onNavigate, t]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || itemId || !visible?.length) return;
    const bounds = L.latLngBounds(visible.map(({ geometry }) => {
      const [lng, lat] = geometry.coordinates;
      return L.latLng(lat, lng);
    }));
    map.fitBounds(bounds, { padding: [28, 28], maxZoom: 14, animate: false });
  }, [mapElement, mapRef, itemId, visible]);
}
