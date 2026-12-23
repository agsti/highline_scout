import { MapPin, ShieldAlert } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { ApiError, fetchCollectionItem, fetchCollectionPage } from "@/lib/api";
import { restrictionText, useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { CollectionItem, CollectionSummary, RestrictionLayerMeta } from "@/types/highliner";
import { Button } from "./ui/button";

const lowercaseWaterNameWords = new Set([
  "a", "al", "as", "d", "da", "das", "de", "del", "dels", "do", "dos",
  "e", "el", "els", "en", "i", "l", "la", "las", "les", "los", "o", "os", "u", "y",
]);

function formatWaterName(name: string | null | undefined): string | null {
  if (!name) return null;
  if (name !== name.toUpperCase()) return name;
  return name.toLowerCase().replace(/\p{L}+/gu, (word: string, offset: number) => (
    offset > 0 && lowercaseWaterNameWords.has(word)
      ? word
      : word.charAt(0).toUpperCase() + word.slice(1)
  ));
}

interface CollectionItemsProps {
  country: string;
  kind: string;
  region: string;
  itemId?: string;
  onSummary: (summary: CollectionSummary) => void;
  onNavigate: (itemId: string) => void;
  restrictionLayers?: RestrictionLayerMeta[];
  exclusion: string;
  onSelect: (item: CollectionItem | undefined) => void;
  onLoaded?: (count: number, ready: boolean) => void;
}

export function CollectionItems({
  country, kind, region, itemId, onSummary, onNavigate, onSelect, restrictionLayers, exclusion,
  onLoaded,
}: CollectionItemsProps) {
  const { lang, t } = useI18n();
  const restrictionId = useId();
  const selectedRow = useRef<HTMLButtonElement>(null);
  const [linkedItem, setLinkedItem] = useState<CollectionItem>();
  const [failedItemId, setFailedItemId] = useState<string>();
  const [items, setItems] = useState<CollectionItem[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [request, setRequest] = useState<{ cursor: string | null }>({ cursor: null });
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => () => onSelect(undefined), [onSelect]);

  useEffect(() => {
    const controller = new AbortController();
    fetchCollectionPage(country, { kind, region }, request.cursor, exclusion, controller.signal).then(
      ({ zones, next_cursor, ...summary }) => {
        if (controller.signal.aborted) return;
        onSummary(summary);
        setItems((previous) => request.cursor ? [...previous, ...zones] : zones);
        setNextCursor(next_cursor);
        setStatus("ready");
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        if (request.cursor && error instanceof ApiError && error.status === 409) {
          setItems([]);
          setNextCursor(null);
          setRequest({ cursor: null });
          return;
        }
        setStatus("error");
      },
    );
    return () => controller.abort();
  }, [country, kind, region, request, exclusion, onSummary]);

  const listedItem = items.find((item) => item.id === itemId);
  const externalItem = linkedItem?.id === itemId ? linkedItem : undefined;
  const selectedItem = listedItem ?? externalItem;
  const pinnedItem = listedItem ? undefined : externalItem;
  const visibleItems = pinnedItem ? [pinnedItem, ...items] : items;

  useEffect(() => {
    onLoaded?.(visibleItems.length, status === "ready");
  }, [onLoaded, status, visibleItems.length]);

  useEffect(() => {
    if (!itemId || selectedItem) return;
    const controller = new AbortController();
    fetchCollectionItem(country, { kind, region }, itemId, controller.signal).then(
      (item) => {
        if (!controller.signal.aborted) setLinkedItem(item);
      },
      () => {
        if (!controller.signal.aborted) setFailedItemId(itemId);
      },
    );
    return () => controller.abort();
  }, [country, kind, region, itemId, selectedItem]);

  useEffect(() => {
    if (!itemId) return;
    onSelect(selectedItem);
    selectedRow.current?.scrollIntoView?.({ block: "nearest" });
  }, [itemId, selectedItem, onSelect]);

  function load(cursor: string | null) {
    setStatus("loading");
    setRequest({ cursor });
  }

  const isRiverCollection = kind === "rivers";
  const riverSource = visibleItems.find(({ zone }) => zone.properties.river_source)
    ?.zone.properties.river_source;
  const waterFeatures = visibleItems.flatMap(({ zone }) => zone.properties.related_features?.features ?? []);
  const bathingSource = waterFeatures.find(({ properties }) => properties.kind === "bathing_site")?.properties.source;
  const surfaceSource = waterFeatures.find(({ properties }) => properties.kind === "surface_water")?.properties.source;

  return (
    <div className="h-full min-h-0 overflow-y-auto overscroll-contain px-4 pb-4 touch-pan-y sm:px-6 sm:pb-6">
      <ol className="space-y-2.5">
        {visibleItems.map((item, index) => {
          const { id, enrichment, zone: { properties } } = item;
          const position = pinnedItem ? index : index + 1;
          const showRank = !isRiverCollection && position > 0;
          const waterName = isRiverCollection ? formatWaterName(properties.river_name) : null;
          const zoneName = enrichment?.name;
          const title = waterName
            ? (zoneName ? t(
                properties.intersects_river ? "collectionWaterOver" : "collectionWaterNear",
                { zone: zoneName, water: waterName },
              ) : waterName)
            : zoneName || (showRank
              ? t("collectionZone", { position })
              : t("collectionUnnamedZone"));
          const layerLabels = properties.restriction_layers?.map((layerId) =>
            restrictionText(layerId, lang, restrictionLayers?.find((layer) => layer.id === layerId)).label,
          ).join(", ");
          const riverKey = waterName
            ? (properties.intersects_river ? "collectionRiverCrossing" : "collectionRiverNearby")
            : (properties.intersects_river ? "collectionUnnamedRiverCrossing" : "collectionUnnamedRiverNearby");
          const riverDetails = properties.river_distance_m === undefined ? undefined : t(riverKey, {
            river: waterName ?? "",
            distance: Math.ceil(properties.river_distance_m).toLocaleString(lang),
          });
          const bathingDetails = properties.bathing_distance_m === undefined ? undefined
            : t("collectionBathingSite", {
              name: properties.bathing_site_name ?? "",
              distance: Math.ceil(properties.bathing_distance_m).toLocaleString(lang),
            });
          const surfaceDetails = properties.water_occurrence === undefined
            || properties.water_months_2024 === undefined
            || properties.surface_water_distance_m === undefined ? undefined
            : t("collectionSurfaceWater", {
              occurrence: properties.water_occurrence,
              months: properties.water_months_2024,
              distance: Math.ceil(properties.surface_water_distance_m).toLocaleString(lang),
            });
          const terrainDetails = properties.water_span_exposure_m === undefined
            || properties.water_anchor_height_difference_m === undefined ? undefined
            : t("collectionWaterTerrain", {
              relief: Math.round(properties.water_span_exposure_m),
              difference: Math.round(properties.water_anchor_height_difference_m),
            });
          const descriptionId = `${restrictionId}-${id}`;
          const riverId = `${descriptionId}-river`;
          const bathingId = `${descriptionId}-bathing`;
          const surfaceId = `${descriptionId}-surface`;
          const terrainId = `${descriptionId}-terrain`;
          const descriptions = [
            riverDetails && riverId, bathingDetails && bathingId, surfaceDetails && surfaceId,
            terrainDetails && terrainId, layerLabels && descriptionId,
          ].filter(Boolean).join(" ");
          return (
            <li key={id} className="rounded-xl border border-hairline bg-card shadow-sm">
              <button
                type="button"
                ref={itemId === id ? selectedRow : undefined}
                onClick={() => onNavigate(id)}
                aria-describedby={descriptions || undefined}
                aria-current={itemId === id ? "location" : undefined}
                className={cn(
                  "flex min-h-16 w-full items-center gap-3 rounded-xl px-3 py-2.5 text-start hover:bg-accent focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring sm:px-4",
                  itemId === id && "bg-accent ring-1 ring-inset ring-primary/40",
                )}
                aria-label={`${title}, ${t("collectionMap")}`}
              >
                {showRank && (
                  <span aria-hidden="true" className="min-w-9 shrink-0 rounded-md bg-secondary px-1.5 py-1 text-center text-xs font-semibold tabular-nums text-primary-deep">
                    {position}
                  </span>
                )}
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold text-primary-deep">{title}</span>
                  <span className="block text-sm text-muted-foreground">
                    {t("collectionExposure", { height: Math.round(properties.height_max).toLocaleString(lang) })}
                  </span>
                  {riverDetails && (
                    <span id={riverId} className="block text-sm text-muted-foreground">
                      {riverDetails}
                    </span>
                  )}
                  {bathingDetails && (
                    <span id={bathingId} className="block text-sm text-muted-foreground">
                      {bathingDetails}
                    </span>
                  )}
                  {surfaceDetails && (
                    <span id={surfaceId} className="block text-sm text-muted-foreground">
                      {surfaceDetails}
                    </span>
                  )}
                  {terrainDetails && (
                    <span id={terrainId} className="block text-sm text-muted-foreground">
                      {terrainDetails}
                    </span>
                  )}
                  {layerLabels && (
                    <span id={descriptionId} className="mt-1 flex items-start gap-1.5 text-xs font-medium text-amber-900">
                      <ShieldAlert aria-hidden="true" className="mt-px h-3.5 w-3.5 shrink-0" />
                      {t("collectionRestrictionOverlap", { layers: layerLabels })}
                    </span>
                  )}
                </span>
                <MapPin aria-hidden="true" className="h-5 w-5 shrink-0 text-primary" />
              </button>
            </li>
          );
        })}
      </ol>
      {riverSource && <p className="mt-3 text-xs text-muted-foreground">{riverSource}</p>}
      {bathingSource && (
        <a href={bathingSource} target="_blank" rel="noreferrer" className="mt-1 block text-xs text-muted-foreground underline">
          {t("collectionBathingSource")}
        </a>
      )}
      {surfaceSource && (
        <a href={surfaceSource} target="_blank" rel="noreferrer" className="mt-1 block text-xs text-muted-foreground underline">
          {t("collectionSurfaceWaterSource")}
        </a>
      )}
      {status === "loading" && <p role="status" className="mt-3 text-sm text-muted-foreground">{t("collectionLoading")}</p>}
      {status === "error" && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <p role="alert" className="text-sm">{t("collectionError")}</p>
          <Button variant="outline" onClick={() => load(request.cursor)}>{t("collectionRetry")}</Button>
        </div>
      )}
      {itemId && !selectedItem && failedItemId === itemId && (
        <p role="alert" className="mt-3 text-sm">{t("collectionItemError")}</p>
      )}
      {status === "ready" && !visibleItems.length && (
        <p>{t(exclusion ? "collectionFilteredEmpty" : "collectionEmpty")}</p>
      )}
      {status === "ready" && nextCursor && (
        <Button variant="outline" className="mt-4 w-full" onClick={() => load(nextCursor)}>
          {t("collectionMore")}
        </Button>
      )}
    </div>
  );
}
