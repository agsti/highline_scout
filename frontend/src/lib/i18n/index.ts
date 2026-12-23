import type { StringKey } from "./strings";

export { I18nProvider, useI18n } from "./I18nProvider";
export { LANGS, STRINGS, type Lang, type StringKey } from "./strings";
export { RESTRICTION_STRINGS, restrictionText, type RestrictionText } from "./restrictionStrings";

export function countedNoun(
  t: (key: StringKey, params?: Record<string, string | number>) => string,
  n: number,
  one: StringKey,
  many: StringKey,
) {
  return t(n === 1 ? one : many, { n });
}
