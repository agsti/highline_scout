import { LANGS, type Lang } from "./i18n/strings";
import localizedSlugs from "../../../highliner/core/localized_slugs.json";
import {
  countryIdFromSlug,
  idFromSlug,
  localizedSlug,
  publicCountrySlug,
  regionSlugs,
} from "./placeSlugs";

export interface CollectionPath {
  kind: string;
  region: string;
  itemId?: string;
}

export const ROUTES = localizedSlugs.routes as unknown as Record<
  Lang, readonly [string, string]
>;

// Localized URL segments map back to the collection kinds used by the API.
export const COLLECTION_SLUGS = localizedSlugs.collection_slugs as unknown as Readonly<
  Record<string, readonly [string, string, string]>
>;

export function readMapPath(pathname: string): {
  country?: string;
  collection?: CollectionPath;
  lang?: Lang;
} {
  const segments = pathname.replace(/\/$/, "").split("/").slice(1);
  const lang = LANGS.find((code) => code === segments[0]);
  const [map, countrySlug, collections, kind, regionSlug, itemId, extra] = lang
    ? segments.slice(1) : segments;
  const [mapSegment, collectionSegment] = ROUTES[lang ?? "en"];
  if (map !== mapSegment || !/^[a-z0-9_-]+$/.test(countrySlug)) return {};
  const country = countryIdFromSlug(countrySlug, lang);
  if (!lang && segments.length === 2) return { country };
  if (collections !== collectionSegment || !kind || !regionSlug || extra !== undefined) return {};

  try {
    return {
      country,
      lang,
      collection: {
        kind: lang
          ? idFromSlug(decodeURIComponent(kind), lang, COLLECTION_SLUGS)
          : decodeURIComponent(kind),
        region: lang
          ? idFromSlug(decodeURIComponent(regionSlug), lang, regionSlugs(country))
          : decodeURIComponent(regionSlug),
        itemId: itemId ? decodeURIComponent(itemId) : undefined,
      },
    };
  } catch {
    return { country };
  }
}

export function publicMapPath(
  country: string, collection: CollectionPath | undefined, lang: Lang,
) {
  const [map, collections] = ROUTES[lang];
  const segments = collection
    ? [
      lang, map, publicCountrySlug(country, lang), collections,
      localizedSlug(collection.kind, lang, COLLECTION_SLUGS),
      localizedSlug(collection.region, lang, regionSlugs(country)),
    ]
    : ["map", publicCountrySlug(country)];
  if (collection?.itemId) segments.push(collection.itemId);
  return "/" + segments.map(encodeURIComponent).join("/");
}

export function countryMapPath(country: string) {
  return `/map/${encodeURIComponent(publicCountrySlug(country))}`;
}

export function writeMapPath(
  country: string, collection: CollectionPath | undefined, lang: Lang, replace = false,
) {
  const url = new URL(window.location.href);
  const pathname = publicMapPath(country, collection, lang);
  if (url.pathname === pathname) return;
  url.pathname = pathname;
  if (replace) window.history.replaceState(window.history.state, "", url);
  else window.history.pushState(window.history.state, "", url);
}
