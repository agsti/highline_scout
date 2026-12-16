import { ArrowLeft, ArrowRight, Mountain, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useI18n } from "@/lib/i18n";
import { fetchCollections } from "@/lib/api";
import type { CollectionSummary, RestrictionLayerMeta } from "@/types/highliner";
import { CollectionItems } from "./CollectionItems";

interface DiscoverControlProps {
  country: string;
  onClose: () => void;
  restrictionLayers?: RestrictionLayerMeta[];
  excludedLayers?: string[];
  onSelect: (center: CollectionSummary["center"]) => void;
}

interface CollectionCardProps {
  title: string;
  image: CollectionSummary["image"];
  onSelect: () => void;
}

function CollectionCard({ title, image, onSelect }: CollectionCardProps) {
  const { t } = useI18n();
  const [failedUrl, setFailedUrl] = useState<string>();
  const cover = image?.image_url && image.image_url !== failedUrl ? image : undefined;

  return (
    <li className="min-w-0 overflow-hidden rounded-xl border border-hairline bg-card shadow-sm">
      <button
        type="button"
        onClick={onSelect}
        className="group relative isolate flex aspect-[16/10] min-h-40 w-full items-end overflow-hidden bg-gradient-to-br from-primary to-ink text-start text-white focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-4 focus-visible:outline-white"
      >
        {cover ? (
          <img
            src={cover.image_url}
            alt=""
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
          <span className="text-lg font-bold leading-tight drop-shadow-sm">{title}</span>
          <ArrowRight aria-hidden="true" className="h-8 w-8 shrink-0 rounded-full border border-white/40 bg-black/25 p-1.5 group-hover:bg-white group-hover:text-primary-deep" />
        </span>
      </button>
      {cover && (cover.image_source || cover.image_creator || cover.image_license) && (
        <p className="flex flex-wrap gap-x-1.5 px-3 py-2 text-xs leading-snug text-muted-foreground">
          {cover.image_source ? (
            <a href={cover.image_source} className="underline underline-offset-2" target="_blank" rel="noreferrer">
              {t("discoverPhotoCredit")}{cover.image_creator ? ` · ${cover.image_creator}` : ""}
            </a>
          ) : cover.image_creator}
          {cover.image_license_url && cover.image_license ? (
            <a href={cover.image_license_url} className="underline underline-offset-2" target="_blank" rel="noreferrer">
              {cover.image_license}
            </a>
          ) : cover.image_license}
        </p>
      )}
    </li>
  );
}

function DiscoverCollections({ country, onSelect }: {
  country: string;
  onSelect: (collection: CollectionSummary) => void;
}) {
  const { lang, t } = useI18n();
  const [collections, setCollections] = useState<CollectionSummary[]>();
  const [failed, setFailed] = useState(false);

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

  if (failed) return <p role="alert" className="px-4 pb-4 sm:px-6">{t("discoverError")}</p>;
  if (!collections) return <p role="status" className="px-4 pb-4 sm:px-6">{t("discoverLoading")}</p>;
  if (!collections.length) return <p className="px-4 pb-4 sm:px-6">{t("discoverEmpty")}</p>;

  return (
    <ul className="grid min-h-0 auto-rows-max content-start items-start gap-4 overflow-y-auto overscroll-contain px-4 pb-4 sm:grid-cols-2 sm:px-6 sm:pb-6 md:grid-cols-1 md:px-4">
      {collections.map((collection) => (
        <CollectionCard
          key={JSON.stringify([collection.kind, collection.region])}
          title={collection.names?.[lang] ?? collection.name}
          image={collection.image}
          onSelect={() => onSelect(collection)}
        />
      ))}
    </ul>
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

export function DiscoverControl({
  country, onClose, onSelect, restrictionLayers, excludedLayers = [],
}: DiscoverControlProps) {
  const { lang, t } = useI18n();
  const [selection, setSelection] = useState<{ country: string; collection: CollectionSummary }>();
  const collection = selection?.country === country ? selection.collection : undefined;
  const exclusion = [...excludedLayers].sort().join(",");

  return (
    <aside
      id="discover-sidebar"
      aria-labelledby="discover-sidebar-title"
      className="grid h-[48dvh] min-h-0 shrink-0 grid-rows-[auto_minmax(0,1fr)] gap-4 border-t border-hairline bg-background shadow-panel md:h-full md:w-[min(36vw,26rem)] md:border-l md:border-t-0"
    >
      <header className="relative border-b border-hairline px-4 pb-3 pe-14 pt-4 sm:px-6 sm:pe-14 md:px-4 md:pe-14">
        <button
          type="button"
          aria-label={t("close")}
          onClick={onClose}
          className="absolute right-2 top-2 grid h-11 w-11 place-items-center rounded-lg text-muted-foreground hover:bg-accent hover:text-primary-deep focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring"
        >
          <X aria-hidden="true" className="h-5 w-5" />
        </button>
        {collection && (
          <button
            type="button"
            autoFocus
            onClick={() => setSelection(undefined)}
            className="mb-1 inline-flex min-h-9 items-center gap-2 rounded-md text-sm font-semibold text-primary-deep underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring"
          >
            <ArrowLeft aria-hidden="true" className="h-4 w-4" />
            {t("collectionBack")}
          </button>
        )}
        <h2 id="discover-sidebar-title" className="text-xl font-bold leading-tight text-primary-deep">
          {collection ? collection.names?.[lang] ?? collection.name : t("discover")}
        </h2>
        <p className="mt-1.5 text-sm text-muted-foreground">
          {t(collection?.kind === "rivers" ? "collectionRiverDescription"
            : collection ? "collectionDescription" : "discoverDescription")}
        </p>
      </header>
      {collection ? (
        <CollectionItems
          key={JSON.stringify([country, collection.kind, collection.region, exclusion])}
          country={country}
          collection={collection}
          restrictionLayers={restrictionLayers}
          exclusion={exclusion}
          onSelect={onSelect}
        />
      ) : (
        <DiscoverCollections
          key={country}
          country={country}
          onSelect={(nextCollection) => setSelection({ country, collection: nextCollection })}
        />
      )}
    </aside>
  );
}
