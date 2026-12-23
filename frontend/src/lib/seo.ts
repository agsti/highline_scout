import { fetchCollections, fetchCountries, fetchRegions } from "./api";
import type { Lang } from "./i18n";
import { LANGS } from "./i18n/strings";
import {
  COLLECTION_SLUGS,
  ROUTES,
  readMapPath,
  type CollectionPath,
} from "./mapPath";
import { localizedSlug, publicCountrySlug, publicRegionSlug } from "./placeSlugs";

// For SEO: use one canonical production origin in all browser-side metadata.
const ORIGIN = "https://highlinescout.com";

// For SEO: keep the social-card URL, dimensions, and alt text in one shared definition.
export const SOCIAL_CARD = {
  url: `${ORIGIN}/social-card.jpg`,
  width: "1200",
  height: "630",
  alt: "Highline Scout logo on a forest-green background",
};

export interface SeoPage {
  title: string;
  description: string;
  canonical: string;
  lang: Lang;
  alternates: Record<Lang | "x-default", string>;
}

export interface SeoStats {
  kind?: string;
  country?: string;
  name?: string;
  region_count?: number;
  zone_count?: number;
  max_exposure_m?: number | null;
  max_length_m?: number | null;
  region_label?: string;
}

// For SEO: stable locale URLs let crawlers associate alternate language pages.
const METHODOLOGY_PATHS: Record<Lang, string> = {
  ca: "/ca/how-it-works",
  es: "/es/how-it-works",
  en: "/en/how-it-works",
};

const METHODOLOGY_COPY: Record<Lang, Pick<SeoPage, "title" | "description">> = {
  ca: {
    title: "Com funciona | Highline Scout",
    description: "Descobreix com Highline Scout troba ancoratges al cingle, els emparella sobre el buit i ordena possibles zones per explorar.",
  },
  es: {
    title: "Cómo funciona | Highline Scout",
    description: "Descubre cómo Highline Scout encuentra anclajes en el acantilado, los empareja sobre el vacío y ordena posibles zonas para explorar.",
  },
  en: {
    title: "How it works | Highline Scout",
    description: "Learn how Highline Scout finds cliff anchors, pairs them across deep gaps, and ranks potential highline zones to scout.",
  },
};

const HOME_PAGE: SeoPage = {
  title: "HighlineScout | The smarter way to scout your next line",
  description: "Scout potential highline zones from lidar terrain, filter lines by length and exposure, and review ranked spots before visiting.",
  canonical: ORIGIN,
  lang: "en",
  alternates: { ca: ORIGIN, es: ORIGIN, en: ORIGIN, "x-default": ORIGIN },
};

const MAP_TITLE = "{name} highline map · {regions} | Highline Scout";
const MAP_DESCRIPTIONS = {
  withZones: "Explore {regions} in {name}, with {count} ranked scouting zones and peak modeled exposure of {exposure} m.",
  regionsOnly: "Explore {regions} of potential highline scouting zones in {name} with Highline Scout.",
};

const COLLECTION_DESCRIPTIONS: Record<Lang, { full: string; count: string; plain: string }> = {
  ca: {
    full: "{count} zones de highline ordenades a {region}, amb una exposició modelada màxima de {exposure} m i llargs de fins a {length} m.",
    count: "{count} zones de highline ordenades a {region} per revisar amb Highline Scout.",
    plain: "Revisa possibles zones de highline a {region} amb Highline Scout.",
  },
  es: {
    full: "{count} zonas de highline ordenadas en {region}, con una exposición modelada máxima de {exposure} m y vanos de hasta {length} m.",
    count: "{count} zonas de highline ordenadas en {region} para revisar con Highline Scout.",
    plain: "Revisa posibles zonas de highline en {region} con Highline Scout.",
  },
  en: {
    full: "{count} ranked highline scouting zones in {region}, with peak modeled exposure of {exposure} m and spans up to {length} m.",
    count: "{count} ranked highline scouting zones in {region} to review with Highline Scout.",
    plain: "Review potential highline scouting zones in {region} with Highline Scout.",
  },
};

const FALLBACK_COLLECTION_NAMES: Record<string, Record<Lang, string>> = {
  exposure: {
    ca: "Els spots més exposats de {region}",
    es: "Los spots más expuestos de {region}",
    en: "The most exposed spots in {region}",
  },
  rivers: {
    ca: "Spots prop de rius a {region}",
    es: "Spots cerca de ríos en {region}",
    en: "Spots near rivers in {region}",
  },
};

function methodologyPage(lang: Lang): SeoPage {
  const alternates = Object.fromEntries(
    Object.entries(METHODOLOGY_PATHS).map(([code, path]) => [code, `${ORIGIN}${path}`]),
  ) as Record<Lang, string>;

  return {
    ...METHODOLOGY_COPY[lang],
    canonical: `${ORIGIN}${METHODOLOGY_PATHS[lang]}`,
    lang,
    alternates: { ...alternates, "x-default": alternates.en },
  };
}

function formatPlaceId(value: string): string {
  return value
    .split(/[_-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ") || value;
}

function interpolate(template: string, values: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (match, name: string) => values[name] ?? match);
}

function encodePath(segments: string[]): string {
  return `/${segments.map(encodeURIComponent).join("/")}`;
}

function collectionPathname(
  lang: Lang, country: string, collection: CollectionPath,
): string {
  const [map, collections] = ROUTES[lang];
  const segments = [
    lang,
    map,
    publicCountrySlug(country, lang),
    collections,
    localizedSlug(collection.kind, lang, COLLECTION_SLUGS),
    publicRegionSlug(collection.region, country, lang),
  ];
  if (collection.itemId) segments.push(collection.itemId);
  return encodePath(segments);
}

function regionLabel(count: number): string {
  return count === 1 ? "1 mapped region" : `${count} mapped regions`;
}

function zoneLabel(count: number, lang: Lang): string {
  if (lang === "ca") return count === 1 ? "1 zona" : `${count} zones`;
  if (lang === "es") return count === 1 ? "1 zona" : `${count} zonas`;
  return count === 1 ? "1 zone" : `${count} zones`;
}

function meters(value: number): string {
  return String(Math.round(value));
}

function mapPage(country: string, stats?: SeoStats): SeoPage {
  const canonical = `${ORIGIN}/map/${encodeURIComponent(publicCountrySlug(country))}`;
  const name = stats?.name || formatPlaceId(country);
  const regions = regionLabel(stats?.region_count ?? 0);
  const title = stats?.region_count
    ? interpolate(MAP_TITLE, { name, regions })
    : `${name} highline scouting map | Highline Scout`;
  const description = stats?.region_count
    ? (stats.zone_count && stats.max_exposure_m != null
      ? interpolate(MAP_DESCRIPTIONS.withZones, {
        regions, name, count: String(stats.zone_count),
        exposure: meters(stats.max_exposure_m),
      })
      : interpolate(MAP_DESCRIPTIONS.regionsOnly, { regions, name }))
    : interpolate(MAP_DESCRIPTIONS.regionsOnly, {
      regions: "mapped regions", name,
    });
  return {
    title,
    description,
    canonical,
    lang: "en",
    // /map/{country} is unlocalized, so every alternate stays on this URL.
    alternates: { ca: canonical, es: canonical, en: canonical, "x-default": canonical },
  };
}

function collectionName(kind: string, region: string, lang: Lang): string {
  const template = FALLBACK_COLLECTION_NAMES[kind]?.[lang];
  const regionLabelText = formatPlaceId(region);
  if (template) return interpolate(template, { region: regionLabelText });
  return `${formatPlaceId(kind)} · ${regionLabelText}`;
}

function collectionDescription(lang: Lang, region: string, stats?: SeoStats): string {
  const templates = COLLECTION_DESCRIPTIONS[lang];
  const count = stats?.zone_count ?? 0;
  if (count && stats?.max_exposure_m != null && stats.max_length_m != null) {
    return interpolate(templates.full, {
      count: String(count),
      region,
      exposure: meters(stats.max_exposure_m),
      length: meters(stats.max_length_m),
    });
  }
  if (count) return interpolate(templates.count, { count: String(count), region });
  return interpolate(templates.plain, { region });
}

function collectionPage(
  lang: Lang, country: string, collection: CollectionPath, stats?: SeoStats,
): SeoPage {
  const name = stats?.name || collectionName(collection.kind, collection.region, lang);
  const region = stats?.region_label || formatPlaceId(collection.region);
  const paths = Object.fromEntries(
    LANGS.map((code) => [code, `${ORIGIN}${collectionPathname(code, country, collection)}`]),
  ) as Record<Lang, string>;
  const zones = stats?.zone_count ? zoneLabel(stats.zone_count, lang) : "";
  return {
    title: zones ? `${name} · ${zones} | Highline Scout` : `${name} | Highline Scout`,
    description: collectionDescription(lang, region, stats),
    canonical: paths[lang],
    lang,
    alternates: { ...paths, "x-default": paths.en },
  };
}

function looksLikePublicMapPath(pathname: string): boolean {
  return /^\/map\/[^/]+$/.test(pathname)
    || /^\/(ca|es|en)\/(mapa|map)\/[^/]+\/(colleccions|colecciones|collections)\//.test(pathname);
}

export function readInjectedSeoStats(): SeoStats | undefined {
  if (typeof document === "undefined") return undefined;
  const raw = document.querySelector('meta[name="highliner-seo-stats"]')?.getAttribute("content");
  if (!raw) return undefined;
  try {
    return JSON.parse(raw) as SeoStats;
  } catch {
    return undefined;
  }
}

export async function loadSeoStats(
  pathname: string, signal?: AbortSignal,
): Promise<SeoStats | undefined> {
  const parsed = readMapPath(pathname);
  if (parsed.country && parsed.collection) {
    const collections = await fetchCollections(parsed.country, signal);
    const match = collections.find((entry) => (
      entry.kind === parsed.collection?.kind && entry.region === parsed.collection.region
    ));
    if (!match) return undefined;
    return {
      kind: "collection",
      name: match.names?.[parsed.lang ?? "en"] || match.name,
      zone_count: match.zone_count,
      max_exposure_m: match.max_exposure_m,
      max_length_m: match.max_length_m,
      region_label: formatPlaceId(parsed.collection.region),
    };
  }
  if (parsed.country && !parsed.collection) {
    const [regions, collections, countries] = await Promise.all([
      fetchRegions(parsed.country, signal),
      fetchCollections(parsed.country, signal).catch(() => []),
      fetchCountries(signal).catch(() => []),
    ]);
    const zoneCount = collections.reduce((sum, entry) => sum + (entry.zone_count ?? 0), 0);
    const exposures = collections
      .map((entry) => entry.max_exposure_m)
      .filter((value): value is number => value != null);
    const country = countries.find((entry) => entry.id === parsed.country);
    return {
      kind: "map",
      country: parsed.country,
      name: country?.display_name || formatPlaceId(parsed.country),
      region_count: regions.length,
      zone_count: zoneCount,
      max_exposure_m: exposures.length ? Math.max(...exposures) : null,
    };
  }
  return undefined;
}

// For SEO: keep React's metadata aligned with server-rendered crawler metadata.
export function seoForPath(pathname: string, stats?: SeoStats): SeoPage {
  const lang = (Object.entries(METHODOLOGY_PATHS) as [Lang, string][]).find(
    ([, path]) => path === pathname,
  )?.[0];
  if (lang) return methodologyPage(lang);
  if (pathname === "/" || pathname === "/index.html") return HOME_PAGE;

  const parsed = readMapPath(pathname);
  if (parsed.country && parsed.collection && parsed.lang) {
    return collectionPage(parsed.lang, parsed.country, parsed.collection, stats);
  }
  if (parsed.country && !parsed.collection) return mapPage(parsed.country, stats);
  if (looksLikePublicMapPath(pathname)) {
    const canonical = `${ORIGIN}${pathname}`;
    return {
      ...HOME_PAGE,
      canonical,
      alternates: {
        ca: canonical, es: canonical, en: canonical, "x-default": canonical,
      },
    };
  }
  return HOME_PAGE;
}
