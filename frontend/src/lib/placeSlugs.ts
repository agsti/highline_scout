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

function hyphenateId(id: string): string {
  return id.replace(/_/g, "-");
}

function idFromHyphenated(slug: string): string {
  return slug.includes("_") ? slug : slug.replace(/-/g, "_");
}

// Public map URLs use hyphenated region slugs; internal IDs keep underscores.
export function publicRegionSlug(id: string, country: string, lang?: Lang): string {
  const slugs = regionSlugs(country);
  if (slugs && Object.prototype.hasOwnProperty.call(slugs, id)) {
    return slugs[id][INDEX[lang ?? "en"]];
  }
  return hyphenateId(id);
}

export function regionIdFromSlug(slug: string, country: string, lang?: Lang): string {
  const slugs = regionSlugs(country);
  if (slugs && Object.prototype.hasOwnProperty.call(slugs, slug)) return slug;
  const lookupLang = lang ?? "en";
  if (slugs) {
    const found = Object.keys(slugs).find((id) => slugs[id][INDEX[lookupLang]] === slug);
    if (found) return found;
  }
  return idFromHyphenated(slug);
}

// Public map URLs use hyphenated country slugs; internal IDs keep underscores.
export function publicCountrySlug(id: string, lang?: Lang): string {
  if (Object.prototype.hasOwnProperty.call(COUNTRY_SLUGS, id)) {
    return COUNTRY_SLUGS[id][INDEX[lang ?? "en"]];
  }
  return id.replace(/_/g, "-");
}

export function countryIdFromSlug(slug: string, lang?: Lang): string {
  if (Object.prototype.hasOwnProperty.call(COUNTRY_SLUGS, slug)) return slug;
  const lookupLang = lang ?? "en";
  const found = Object.keys(COUNTRY_SLUGS).find(
    (id) => COUNTRY_SLUGS[id][INDEX[lookupLang]] === slug,
  );
  if (found) return found;
  return slug.includes("_") ? slug : slug.replace(/-/g, "_");
}
