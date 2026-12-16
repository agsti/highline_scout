import { MapPin, ShieldAlert } from "lucide-react";
import { useEffect, useId, useState } from "react";
import { ApiError, fetchCollectionPage } from "@/lib/api";
import { restrictionText, useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { CollectionItem, CollectionSummary, RestrictionLayerMeta } from "@/types/highliner";
import { Button } from "./ui/button";

interface CollectionItemsProps {
  country: string;
  collection: CollectionSummary;
  restrictionLayers?: RestrictionLayerMeta[];
  exclusion: string;
  onSelect: (center: CollectionSummary["center"]) => void;
}

export function CollectionItems({
  country, collection, onSelect, restrictionLayers, exclusion,
}: CollectionItemsProps) {
  const { lang, t } = useI18n();
  const restrictionId = useId();
  const [selectedId, setSelectedId] = useState<string>();
  const [items, setItems] = useState<CollectionItem[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [request, setRequest] = useState<{ cursor: string | null }>({ cursor: null });
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => {
    const controller = new AbortController();
    fetchCollectionPage(country, collection, request.cursor, exclusion, controller.signal).then(
      ({ zones, next_cursor }) => {
        if (controller.signal.aborted) return;
        setItems((previous) => request.cursor ? [...previous, ...zones] : zones);
        setNextCursor(next_cursor);
        setStatus("ready");
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        if (request.cursor && error instanceof ApiError && error.status === 409) {
          setSelectedId(undefined);
          setItems([]);
          setNextCursor(null);
          setRequest({ cursor: null });
          return;
        }
        setStatus("error");
      },
    );
    return () => controller.abort();
  }, [country, collection, request, exclusion]);

  function load(cursor: string | null) {
    setStatus("loading");
    setRequest({ cursor });
  }

  const riverSource = items.find(({ zone }) => zone.properties.river_source)
    ?.zone.properties.river_source;

  return (
    <div className="min-h-0 overflow-y-auto overscroll-contain px-4 pb-4 sm:px-6 sm:pb-6">
      <ol className="space-y-2.5">
        {items.map(({ id, position, enrichment, zone: { properties } }) => {
          const title = enrichment?.name || t("collectionZone", { position });
          const layerLabels = properties.restriction_layers?.map((layerId) =>
            restrictionText(layerId, lang, restrictionLayers?.find((layer) => layer.id === layerId)).label,
          ).join(", ");
          const riverKey = properties.river_name
            ? (properties.intersects_river ? "collectionRiverCrossing" : "collectionRiverNearby")
            : (properties.intersects_river ? "collectionUnnamedRiverCrossing" : "collectionUnnamedRiverNearby");
          const riverDetails = properties.river_distance_m === undefined ? undefined : t(riverKey, {
            river: properties.river_name ?? "",
            distance: Math.ceil(properties.river_distance_m).toLocaleString(lang),
          });
          const descriptionId = `${restrictionId}-${position}`;
          const riverId = `${descriptionId}-river`;
          const descriptions = [
            riverDetails && riverId, layerLabels && descriptionId,
          ].filter(Boolean).join(" ");
          return (
            <li key={id} className="rounded-xl border border-hairline bg-card shadow-sm">
              <button
                type="button"
                onClick={() => {
                  setSelectedId(id);
                  onSelect(properties.center);
                }}
                aria-describedby={descriptions || undefined}
                aria-current={selectedId === id ? "location" : undefined}
                className={cn(
                  "flex min-h-16 w-full items-center gap-3 rounded-xl px-3 py-2.5 text-start hover:bg-accent focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring sm:px-4",
                  selectedId === id && "bg-accent ring-1 ring-inset ring-primary/40",
                )}
                aria-label={`${title}, ${t("collectionMap")}`}
              >
                <span aria-hidden="true" className="min-w-9 shrink-0 rounded-md bg-secondary px-1.5 py-1 text-center text-xs font-semibold tabular-nums text-primary-deep">
                  {position}
                </span>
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
      {status === "loading" && <p role="status" className="mt-3 text-sm text-muted-foreground">{t("collectionLoading")}</p>}
      {status === "error" && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <p role="alert" className="text-sm">{t("collectionError")}</p>
          <Button variant="outline" onClick={() => load(request.cursor)}>{t("collectionRetry")}</Button>
        </div>
      )}
      {status === "ready" && !items.length && (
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
