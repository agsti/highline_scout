import { ArrowLeft, ArrowRight, Mountain, Search, X } from "lucide-react";
import { useCallback, useEffect, useId, useState } from "react";
import { countedNoun, useI18n } from "@/lib/i18n";
import { countryMapPath, publicMapPath, type CollectionPath } from "@/lib/mapPath";
import { isPlainLeftClick } from "@/lib/spaNavigation";
import { fetchCollections } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { CollectionItem, CollectionSummary, RestrictionLayerMeta } from "@/types/highliner";
import { CollectionItems } from "./CollectionItems";
import { useMobilePeek } from "./useMobilePeek";

interface DiscoverControlProps {
  country: string;
  onClose: () => void;
  path?: CollectionPath;
  onNavigate: (path?: CollectionPath) => void;
  restrictionLayers?: RestrictionLayerMeta[];
  excludedLayers?: string[];
  onSelect: (item: CollectionItem | undefined) => void;
  onPeekChange?: (peeking: boolean, height?: number) => void;
}

interface CollectionCardProps {
  title: string;
  href: string;
  image: CollectionSummary["image"];
  onSelect: () => void;
}

function CollectionCard({ title, href, image, onSelect }: CollectionCardProps) {
  const { t } = useI18n();
  const titleId = useId();
  const [failedUrl, setFailedUrl] = useState<string>();
  const cover = image?.image_url && image.image_url !== failedUrl ? image : undefined;

  return (
    <li className="min-w-0 overflow-hidden rounded-xl border border-hairline bg-card shadow-sm">
      <a
        href={href}
        aria-labelledby={titleId}
        onClick={(event) => {
          if (!isPlainLeftClick(event)) return;
          event.preventDefault();
          onSelect();
        }}
        className="group relative isolate flex aspect-[16/10] min-h-40 w-full items-end overflow-hidden bg-gradient-to-br from-primary to-ink text-start text-white focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-4 focus-visible:outline-white"
      >
        {cover ? (
          <img
            src={cover.image_url}
            alt={[
              t("discoverPhotoCredit"),
              cover.image_creator,
              cover.image_source,
              cover.image_license || cover.image_license_url,
            ].filter(Boolean).join(" · ")}
            loading="lazy"
            decoding="async"
            onError={() => setFailedUrl(cover.image_url)}
            className="absolute inset-0 -z-10 h-full w-full object-cover motion-safe:transition-transform motion-safe:duration-300 motion-safe:group-hover:scale-105"
          />
        ) : (
          <Mountain aria-hidden="true" className="absolute right-6 top-5 -z-10 h-24 w-24 text-white/25" strokeWidth={0.9} />
        )}
        <span aria-hidden="true" className="absolute inset-0 -z-10 bg-gradient-to-t from-black/90 via-black/35 to-transparent" />
        <span className="flex w-full items-end justify-between gap-3 p-4">
          <span id={titleId} className="text-lg font-bold leading-tight drop-shadow-sm">{title}</span>
          <ArrowRight aria-hidden="true" className="h-8 w-8 shrink-0 rounded-full border border-white/40 bg-black/25 p-1.5 group-hover:bg-white group-hover:text-primary-deep" />
        </span>
      </a>
    </li>
  );
}

function normalizeSearch(value: string) {
  return value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

function DiscoverCollections({ country, onSelect, onLoaded }: {
  country: string;
  onSelect: (collection: CollectionSummary) => void;
  onLoaded?: (count: number, ready: boolean) => void;
}) {
  const { lang, t } = useI18n();
  const [collections, setCollections] = useState<CollectionSummary[]>();
  const [failed, setFailed] = useState(false);
  const [query, setQuery] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    fetchCollections(country, controller.signal).then(
      (result) => {
        if (!controller.signal.aborted) setCollections(result);
      },
      () => {
        if (!controller.signal.aborted) setFailed(true);
      },
    );
    return () => controller.abort();
  }, [country]);

  useEffect(() => {
    onLoaded?.(collections?.length ?? 0, Boolean(collections) && !failed);
  }, [collections, failed, onLoaded]);

  if (failed) return <p role="alert" className="min-h-0 overflow-y-auto px-4 pb-4 sm:px-6">{t("discoverError")}</p>;
  if (!collections) return <p role="status" className="min-h-0 overflow-y-auto px-4 pb-4 sm:px-6">{t("discoverLoading")}</p>;
  if (!collections.length) return <p className="min-h-0 overflow-y-auto px-4 pb-4 sm:px-6">{t("discoverEmpty")}</p>;

  const terms = normalizeSearch(query.trim()).split(/\s+/);
  const matches = collections.filter((collection) => {
    const title = normalizeSearch(collection.names?.[lang] ?? collection.name);
    return terms.every((term) => title.includes(term));
  });

  return (
    <div className="flex h-full min-h-0 flex-col gap-3 overflow-hidden">
      <label className="relative mx-4 shrink-0 sm:mx-6 md:mx-4">
        <Search aria-hidden="true" className="pointer-events-none absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <input
          type="search"
          aria-label={t("discoverSearch")}
          placeholder={t("discoverSearch")}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="min-h-11 w-full rounded-lg border border-hairline bg-card pe-3 ps-10 text-base placeholder:text-muted-foreground focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring md:text-sm"
        />
      </label>
      {matches.length ? (
        <ul className="grid min-h-0 flex-1 auto-rows-max content-start items-start gap-4 overflow-y-auto overscroll-contain px-4 pb-4 touch-pan-y sm:grid-cols-2 sm:px-6 sm:pb-6 md:grid-cols-1 md:px-4">
          {matches.map((collection) => (
            <CollectionCard
              key={JSON.stringify([collection.kind, collection.region])}
              title={collection.names?.[lang] ?? collection.name}
              href={publicMapPath(country, collection, lang)}
              image={collection.image}
              onSelect={() => onSelect(collection)}
            />
          ))}
        </ul>
      ) : (
        <p role="status" className="px-4 pb-4 text-sm text-muted-foreground sm:px-6 md:px-4">
          {t("discoverSearchEmpty")}
        </p>
      )}
    </div>
  );
}

export function DiscoverTrigger({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  const { t } = useI18n();

  return (
    <button
      type="button"
      aria-expanded={open}
      aria-controls={open ? "discover-sidebar" : undefined}
      onClick={onToggle}
      className="absolute right-3 top-[78px] z-[1000] flex min-h-11 items-center gap-2 rounded-full bg-primary px-4 text-[13px] font-bold text-primary-foreground shadow-filter-pill hover:bg-primary-deep focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 md:right-4 md:top-[76px]"
    >
      <svg aria-hidden="true" className="h-[18px] w-[18px]" viewBox="0 0 20 20" fill="none">
        <path d="M10 1 19 10 10 19 1 10Z" stroke="currentColor" />
        <path d="m7 13 2-6 5-2-2 6Z" fill="currentColor" />
      </svg>
      {t("discover")}
    </button>
  );
}

function selectedZoneLabel(
  item: CollectionItem,
  kind: string | undefined,
  t: ReturnType<typeof useI18n>["t"],
) {
  const zoneName = item.enrichment?.name;
  if (kind === "rivers" && item.zone.properties.river_name) {
    return zoneName ?? item.zone.properties.river_name;
  }
  return zoneName || t("collectionZone", { position: item.position });
}

export function DiscoverControl({
  country, onClose, onSelect, path, onNavigate, restrictionLayers, excludedLayers = [],
  onPeekChange,
}: DiscoverControlProps) {
  const { lang, t } = useI18n();
  const [selection, setSelection] = useState<{ country: string; collection: CollectionSummary }>();
  const [selectedItem, setSelectedItem] = useState<CollectionItem>();
  const [loadedCount, setLoadedCount] = useState(0);
  const [loadedReady, setLoadedReady] = useState(false);
  const summary = selection?.country === country ? selection.collection : undefined;
  const collection = summary?.kind === path?.kind && summary?.region === path?.region
    ? summary : undefined;
  const kind = path?.kind;
  const region = path?.region;
  const peekResetKey = JSON.stringify([country, kind ?? "", region ?? ""]);
  const peek = useMobilePeek(peekResetKey);
  const setSummary = useCallback((summary: CollectionSummary) => {
    setSelection({ country, collection: summary });
  }, [country]);
  const handleLoaded = useCallback((count: number, ready: boolean) => {
    setLoadedCount(count);
    setLoadedReady(ready);
  }, []);
  const handleSelect = useCallback((item: CollectionItem | undefined) => {
    setSelectedItem(item);
    onSelect(item);
  }, [onSelect]);
  const exclusion = [...excludedLayers].sort().join(",");
  const title = collection?.names?.[lang] ?? collection?.name ?? t("discover");
  const description = t(kind === "rivers" ? "collectionRiverDescription"
    : path ? "collectionDescription" : "discoverDescription");
  const peekSummary = path
    ? (selectedItem && path.itemId === selectedItem.id
      ? `${selectedZoneLabel(selectedItem, kind, t)} · ${t("collectionExposure", {
        height: Math.round(selectedItem.zone.properties.height_max).toLocaleString(lang),
      })}`
      : [description, loadedReady
        ? countedNoun(t, loadedCount, "zoneCount", "zonesCount")
        : t("collectionLoading")]
        .join(" · "))
    : [description, loadedReady
      ? countedNoun(t, loadedCount, "discoverCollectionCount", "discoverCollectionsCount")
      : t("discoverLoading")]
      .join(" · ");

  useEffect(() => {
    const sheet = peek.sheetRef.current;
    const report = () => {
      onPeekChange?.(peek.peeking, peek.peeking ? sheet?.getBoundingClientRect().height : 0);
    };
    report();
    if (!peek.peeking || !sheet || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(report);
    observer.observe(sheet);
    return () => observer.disconnect();
  }, [onPeekChange, peek.peeking, peek.sheetRef, title, peekSummary]);

  useEffect(() => () => onPeekChange?.(false), [onPeekChange]);

  useEffect(() => {
    setLoadedCount(0);
    setLoadedReady(false);
  }, [country, path?.kind, path?.region]);

  useEffect(() => {
    if (!path?.itemId) setSelectedItem(undefined);
  }, [path?.itemId]);

  return (
    <aside
      id="discover-sidebar"
      ref={peek.sheetRef}
      aria-labelledby="discover-sidebar-title"
      data-peek={peek.peeking ? "collapsed" : "expanded"}
      style={peek.dragHeight ? { height: `${peek.dragHeight}px` } : undefined}
      className={cn(
        "grid min-h-0 w-full min-w-0 shrink-0 grid-cols-[minmax(0,1fr)] overflow-hidden rounded-t-2xl border-t border-hairline bg-background pb-[env(safe-area-inset-bottom)] shadow-panel md:h-full md:w-[min(36vw,26rem)] md:rounded-none md:border-l md:border-t-0 md:pb-0",
        peek.peeking
          ? "h-auto min-h-[calc(8.5rem+env(safe-area-inset-bottom))] grid-rows-[auto] gap-0"
          : "grid-rows-[auto_minmax(0,1fr)] gap-4",
        !peek.peeking && (path
          ? "h-[min(72dvh,calc(100dvh-15rem))]"
          : "h-[min(88dvh,calc(100dvh-4.75rem))]"),
        peek.dragHeight ? "motion-safe:transition-none" : "motion-safe:transition-[height] motion-safe:duration-200 motion-safe:ease-out",
      )}
    >
      <header
        className={cn(
          "relative min-w-0 overflow-x-hidden border-b border-hairline px-4 pe-14 sm:px-6 sm:pe-14 md:px-4 md:pe-14 md:pt-4",
          peek.peeking ? "pb-3 pt-12" : "pb-3 pt-12 md:pt-4",
          peek.mobile && "touch-none select-none",
        )}
        {...peek.headerHandlers}
        onClick={() => {
          if (peek.peeking) peek.expandIfCollapsed();
        }}
      >
        <button
          type="button"
          aria-label={peek.peeking ? t("panelExpand") : t("panelMinimize")}
          aria-expanded={!peek.peeking}
          aria-controls="discover-sidebar"
          onClick={(event) => {
            event.stopPropagation();
            peek.toggle();
          }}
          className="absolute left-1/2 top-1 z-10 flex min-h-11 w-16 -translate-x-1/2 items-center justify-center md:hidden"
        >
          <span aria-hidden="true" className="h-1.5 w-10 rounded-full bg-muted-foreground/40" />
        </button>
        <button
          type="button"
          data-peek-ignore=""
          aria-label={t("close")}
          onClick={onClose}
          className="absolute right-2 top-2 z-20 grid h-11 w-11 place-items-center rounded-lg text-muted-foreground hover:bg-accent hover:text-primary-deep focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring"
        >
          <X aria-hidden="true" className="h-5 w-5" />
        </button>
        {path && !peek.peeking && (
          <a
            href={countryMapPath(country)}
            data-peek-ignore=""
            autoFocus
            onClick={(event) => {
              if (!isPlainLeftClick(event)) return;
              event.preventDefault();
              onNavigate();
            }}
            className="mb-1 inline-flex min-h-9 items-center gap-2 rounded-md text-sm font-semibold text-primary-deep underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring"
          >
            <ArrowLeft aria-hidden="true" className="h-4 w-4" />
            {t("collectionBack")}
          </a>
        )}
        {path ? (
          <h1
            id="discover-sidebar-title"
            className="min-w-0 break-words text-xl font-bold leading-tight text-primary-deep"
          >
            {title}
          </h1>
        ) : (
          <h2
            id="discover-sidebar-title"
            className="min-w-0 break-words text-xl font-bold leading-tight text-primary-deep"
          >
            {title}
          </h2>
        )}
        <p className="mt-1.5 min-w-0 break-words text-sm text-muted-foreground">
          {peek.peeking ? peekSummary : description}
        </p>
      </header>
      <div className={cn("h-full min-h-0 min-w-0 overflow-hidden", peek.peeking && "max-md:hidden")}>
        {kind && region ? (
          <CollectionItems
            key={JSON.stringify([country, kind, region, exclusion])}
            country={country}
            kind={kind}
            region={region}
            itemId={path?.itemId}
            onSummary={setSummary}
            onNavigate={(itemId) => onNavigate({ kind, region, itemId })}
            restrictionLayers={restrictionLayers}
            exclusion={exclusion}
            onSelect={handleSelect}
            onLoaded={handleLoaded}
          />
        ) : (
          <DiscoverCollections
            key={country}
            country={country}
            onLoaded={handleLoaded}
            onSelect={(nextCollection) => {
              setSelection({ country, collection: nextCollection });
              onNavigate({ kind: nextCollection.kind, region: nextCollection.region });
            }}
          />
        )}
      </div>
    </aside>
  );
}
