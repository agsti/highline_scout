import type { Lang } from "./i18n";
import { LANGS } from "./i18n/strings";
import {
  COLLECTION_SLUGS,
  ROUTES,
  readMapPath,
  type CollectionPath,
} from "./mapPath";
import { localizedSlug, publicCountrySlug, regionSlugs } from "./placeSlugs";

// For SEO: use one canonical production origin in all browser-side metadata.
const ORIGIN = "https://highlinescout.com";

// For SEO: keep the social-card URL, dimensions, and alt text in one shared definition.
export const SOCIAL_CARD = {
  url: `${ORIGIN}/social-card.png`,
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

// For SEO: stable locale URLs let crawlers associate alternate language pages.
const METHODOLOGY_PATHS: Record<Lang, string> = {
  ca: "/ca/how-it-works",
  es: "/es/how-it-works",
  en: "/en/how-it-works",
};

const METHODOLOGY_COPY: Record<Lang, Pick<SeoPage, "title" | "description">> = {
  ca: {
    title: "Com funciona | Highline Scout",
    description: "Descobreix possibles spots de highline per explorar amb Highline Scout.",
  },
  es: {
    title: "Cómo funciona | Highline Scout",
    description: "Descubre posibles spots de highline para explorar con Highline Scout.",
  },
  en: {
    title: "How it works | Highline Scout",
    description: "Find potential highline spots to scout with Highline Scout.",
  },
};

const HOME_PAGE: SeoPage = {
  title: "HighlineScout | The smarter way to scout your next line",
  description: "Find potential highline spots to scout with Highline Scout.",
  canonical: ORIGIN,
  lang: "en",
  alternates: { ca: ORIGIN, es: ORIGIN, en: ORIGIN, "x-default": ORIGIN },
};

const MAP_COPY = {
  title: "{name} highline scouting map | Highline Scout",
  description: "Explore potential highline scouting zones in {name} with Highline Scout.",
};

const COLLECTION_DESCRIPTIONS: Record<Lang, string> = {
  ca: "{name}. Possibles zones de highline per explorar amb Highline Scout.",
  es: "{name}. Posibles zonas de highline para explorar con Highline Scout.",
  en: "{name}. Potential highline scouting zones to review with Highline Scout.",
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
    localizedSlug(collection.region, lang, regionSlugs(country)),
  ];
  if (collection.itemId) segments.push(collection.itemId);
  return encodePath(segments);
}

function mapPage(country: string): SeoPage {
  const canonical = `${ORIGIN}/map/${encodeURIComponent(publicCountrySlug(country))}`;
  const name = formatPlaceId(country);
  return {
    title: interpolate(MAP_COPY.title, { name }),
    description: interpolate(MAP_COPY.description, { name }),
    canonical,
    lang: "en",
    // /map/{country} is unlocalized, so every alternate stays on this URL.
    alternates: { ca: canonical, es: canonical, en: canonical, "x-default": canonical },
  };
}

function collectionName(kind: string, region: string, lang: Lang): string {
  const template = FALLBACK_COLLECTION_NAMES[kind]?.[lang];
  const regionLabel = formatPlaceId(region);
  if (template) return interpolate(template, { region: regionLabel });
  return `${formatPlaceId(kind)} · ${regionLabel}`;
}

function collectionPage(
  lang: Lang, country: string, collection: CollectionPath,
): SeoPage {
  const name = collectionName(collection.kind, collection.region, lang);
  const paths = Object.fromEntries(
    LANGS.map((code) => [code, `${ORIGIN}${collectionPathname(code, country, collection)}`]),
  ) as Record<Lang, string>;
  return {
    title: `${name} | Highline Scout`,
    description: interpolate(COLLECTION_DESCRIPTIONS[lang], { name }),
    canonical: paths[lang],
    lang,
    alternates: { ...paths, "x-default": paths.en },
  };
}

function looksLikePublicMapPath(pathname: string): boolean {
  return /^\/map\/[^/]+$/.test(pathname)
    || /^\/(ca|es|en)\/(mapa|map)\/[^/]+\/(colleccions|colecciones|collections)\//.test(pathname);
}

// For SEO: keep React's metadata aligned with server-rendered crawler metadata.
export function seoForPath(pathname: string): SeoPage {
  const lang = (Object.entries(METHODOLOGY_PATHS) as [Lang, string][]).find(
    ([, path]) => path === pathname,
  )?.[0];
  if (lang) return methodologyPage(lang);
  if (pathname === "/" || pathname === "/index.html") return HOME_PAGE;

  const parsed = readMapPath(pathname);
  if (parsed.country && parsed.collection && parsed.lang) {
    return collectionPage(parsed.lang, parsed.country, parsed.collection);
  }
  if (parsed.country && !parsed.collection) return mapPage(parsed.country);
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
