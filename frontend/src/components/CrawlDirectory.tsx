import { useEffect, useState, type MouseEvent } from "react";
import { fetchCollections, fetchCountries } from "@/lib/api";
import { LANGS, useI18n, type Lang } from "@/lib/i18n";
import { countryMapPath, publicMapPath } from "@/lib/mapPath";
import { isPlainLeftClick } from "@/lib/spaNavigation";
import type { CollectionSummary, CountryEntry } from "@/types/highliner";

const HOW_IT_WORKS_PATHS = {
  ca: "/ca/how-it-works",
  es: "/es/how-it-works",
  en: "/en/how-it-works",
} as const;

interface CrawlDirectoryProps {
  countries?: CountryEntry[];
  visible?: boolean;
  onCountryNavigate?: (country: string) => void;
  onCollectionNavigate?: (country: string, collection: CollectionSummary) => void;
}

function countryLabel(entry: CountryEntry) {
  return entry.display_name ?? entry.id
    .replace(/[_-]+/g, " ")
    .replace(/\b[a-z]/g, (letter) => letter.toUpperCase());
}

export function CrawlDirectory({
  countries: providedCountries,
  visible = false,
  onCountryNavigate,
  onCollectionNavigate,
}: CrawlDirectoryProps) {
  const { lang, t } = useI18n();
  const [countries, setCountries] = useState<CountryEntry[]>(providedCountries ?? []);
  const [collections, setCollections] = useState<Record<string, CollectionSummary[]>>({});

  useEffect(() => {
    if (providedCountries?.length) {
      setCountries(providedCountries);
      return;
    }
    const controller = new AbortController();
    fetchCountries(controller.signal)
      .then((available) => {
        if (!controller.signal.aborted) setCountries(available);
      })
      .catch(() => {
        if (!controller.signal.aborted) setCountries([]);
      });
    return () => controller.abort();
  }, [providedCountries]);

  useEffect(() => {
    if (!countries.length) return;
    const controller = new AbortController();
    Promise.all(countries.map(async (entry) => {
      try {
        const rows = await fetchCollections(entry.id, controller.signal);
        return [entry.id, rows ?? []] as const;
      } catch {
        return [entry.id, [] as CollectionSummary[]] as const;
      }
    })).then((rows) => {
      if (!controller.signal.aborted) setCollections(Object.fromEntries(rows));
    });
    return () => controller.abort();
  }, [countries]);

  function handleCountryClick(
    event: MouseEvent<HTMLAnchorElement>, country: string,
  ) {
    if (!onCountryNavigate || !isPlainLeftClick(event)) return;
    event.preventDefault();
    onCountryNavigate(country);
  }

  function handleCollectionClick(
    event: MouseEvent<HTMLAnchorElement>,
    country: string,
    collection: CollectionSummary,
  ) {
    if (!onCollectionNavigate || !isPlainLeftClick(event)) return;
    event.preventDefault();
    onCollectionNavigate(country, collection);
  }

  return (
    <nav
      aria-label={t("crawlDirectory")}
      className={visible ? "space-y-4" : "sr-only"}
    >
      <h2 className={visible ? "text-xl font-semibold" : undefined}>{t("crawlDirectory")}</h2>
      <section>
        <h3 className={visible ? "text-base font-semibold" : undefined}>{t("crawlCountries")}</h3>
        <ul>
          {countries.map((entry) => (
            <li key={entry.id}>
              <a
                href={countryMapPath(entry.id)}
                onClick={(event) => handleCountryClick(event, entry.id)}
              >
                {countryLabel(entry)}
              </a>
            </li>
          ))}
        </ul>
      </section>
      <section>
        <h3 className={visible ? "text-base font-semibold" : undefined}>{t("crawlCollections")}</h3>
        {countries.map((entry) => {
          const rows = collections[entry.id] ?? [];
          if (!Array.isArray(rows) || !rows.length) return null;
          return (
            <div key={entry.id}>
              <h4 className={visible ? "font-medium" : undefined}>{countryLabel(entry)}</h4>
              <ul>
                {rows.map((collection) => (
                  <li key={`${collection.kind}:${collection.region}`}>
                    <a
                      href={publicMapPath(entry.id, collection, lang)}
                      onClick={(event) => handleCollectionClick(event, entry.id, collection)}
                    >
                      {collection.names?.[lang] ?? collection.name}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </section>
      <section>
        <h3 className={visible ? "text-base font-semibold" : undefined}>{t("howItWorksMenu")}</h3>
        <ul>
          {LANGS.map((code: Lang) => (
            <li key={code}>
              <a href={HOW_IT_WORKS_PATHS[code]}>{t("howItWorksMenu")} ({code.toUpperCase()})</a>
            </li>
          ))}
        </ul>
      </section>
    </nav>
  );
}
