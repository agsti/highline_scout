import type { Lang } from "./i18n/strings";
import localizedSlugs from "../../../highliner/core/localized_slugs.json";

// These are public URL aliases. Keep them stable when display labels change.
// Each row lists Catalan, Spanish, and English slugs in that order.
type Slugs = readonly [ca: string, es: string, en: string];
type PlaceSlugs = Readonly<Record<string, Slugs>>;

export const COUNTRY_SLUGS = localizedSlugs.country_slugs as unknown as PlaceSlugs;

const REGION_SLUGS = localizedSlugs.region_slugs as unknown as Readonly<
  Record<string, PlaceSlugs>
>;

const INDEX = { ca: 0, es: 1, en: 2 } as const;

export function regionSlugs(country: string): PlaceSlugs | undefined {
  return Object.prototype.hasOwnProperty.call(REGION_SLUGS, country)
    ? REGION_SLUGS[country] : undefined;
}

export function localizedSlug(id: string, lang: Lang, slugs?: PlaceSlugs): string {
  return slugs && Object.prototype.hasOwnProperty.call(slugs, id) ? slugs[id][INDEX[lang]] : id;
}

export function idFromSlug(slug: string, lang: Lang, slugs?: PlaceSlugs): string {
  if (!slugs || Object.prototype.hasOwnProperty.call(slugs, slug)) return slug;
  return Object.keys(slugs).find((id) => slugs[id][INDEX[lang]] === slug) ?? slug;
}
