import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type L from "leaflet";
import { AboutDialog } from "./components/AboutDialog";
import { CrawlDirectory } from "./components/CrawlDirectory";
import { DiscoverControl } from "./components/DiscoverControl";
import { FeedbackDialog } from "./components/FeedbackDialog";
import { AppShell } from "./components/AppShell";
import { FilterControls, type LengthRange } from "./components/FilterControls";
import { FiltersPanel } from "./components/FiltersPanel";
import { MapChrome } from "./components/MapChrome";
import { MapView } from "./components/map/MapView";
import { NewsletterDialog } from "./components/NewsletterDialog";
import { RestrictionLayerControls } from "./components/RestrictionLayerControls";
import { RestrictionLegend } from "./components/RestrictionLegend";
import { SafetyDisclaimerDialog } from "./components/SafetyDisclaimerDialog";
import { capture } from "./lib/analytics";
import { fetchCountries, fetchRestrictionLayers } from "./lib/api";
import {
  clearSavedCountry,
  detectCountry,
  readSavedCountry,
  saveCountry,
} from "./lib/countrySelection";
import type { MapViewState } from "./lib/geo";
import { useI18n } from "./lib/i18n";
import { readMapPath, writeMapPath, type CollectionPath } from "./lib/mapPath";
import { DENSITY_MAX_ZOOM } from "./lib/map-style";
import type { CollectionItem, CountryEntry, RestrictionAreaMode, RestrictionLayerMeta } from "./types/highliner";

const DEFAULT_LENGTH_RANGE: LengthRange = [20, 150];
const DEFAULT_MIN_EXPOSURE = 30;
const LOCATION_ZOOM = 13;
const RIVER_OVERLAY_ZOOM = 16;

function clearLinkedViewport() {
  const url = new URL(window.location.href);
  for (const key of ["lat", "lng", "z"]) url.searchParams.delete(key);
  window.history.replaceState(window.history.state, "", url);
}

function isRestrictionAreaMode(value: string | null): value is RestrictionAreaMode {
  return value === "informative" || value === "exclude";
}

function pickInitialRestrictionAreaMode(): RestrictionAreaMode {
  try {
    const saved = window.localStorage.getItem("restrictionAreaMode");
    if (isRestrictionAreaMode(saved)) return saved;
  } catch {
    // Storage can be unavailable in private mode.
  }
  return "exclude";
}

const DISCLAIMER_COOKIE = "safetyDisclaimerAccepted";
const NEWSLETTER_COOKIE = "newsletterPrompted";
const POPUP_COOKIE_MAX_AGE = 365 * 24 * 60 * 60;

function hasPopupCookie(name: string): boolean {
  return document.cookie.split("; ").includes(`${name}=1`);
}

function setPopupCookie(name: string): void {
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${name}=1; Path=/; Max-Age=${POPUP_COOKIE_MAX_AGE}; SameSite=Lax${secure}`;
}

function newsletterAlreadyPrompted(): boolean {
  if (hasPopupCookie(NEWSLETTER_COOKIE)) return true;
  try {
    return window.localStorage.getItem(NEWSLETTER_COOKIE) === "1";
  } catch {
    return false;
  }
}

export function App() {
  const { lang, setLang, t } = useI18n();
  const tRef = useRef(t);
  const [error, setError] = useState<{ id: number; message: string } | null>(null);
  const mapRef = useRef<L.Map>();
  const [draftLengthRange, setDraftLengthRange] = useState<LengthRange>(DEFAULT_LENGTH_RANGE);
  const [draftMinExposure, setDraftMinExposure] = useState(DEFAULT_MIN_EXPOSURE);
  const [appliedLengthRange, setAppliedLengthRange] = useState<LengthRange>(DEFAULT_LENGTH_RANGE);
  const [appliedMinExposure, setAppliedMinExposure] = useState(DEFAULT_MIN_EXPOSURE);
  const [showAnchors, setShowAnchors] = useState(false);
  const [restrictionLayers, setRestrictionLayers] = useState<RestrictionLayerMeta[]>([]);
  const [countries, setCountries] = useState<CountryEntry[]>([]);
  const [locating, setLocating] = useState(false);
  const [locationView, setLocationView] = useState<MapViewState>();
  const [initialPath] = useState(() => readMapPath(window.location.pathname));
  const linkedCountry = initialPath.country;
  const [country, setCountry] = useState(linkedCountry ?? "spain");
  const [collectionPath, setCollectionPath] = useState(initialPath.collection);
  const manualCountryRef = useRef(false);
  const [enabledRestrictions, setEnabledRestrictions] = useState<string[]>([]);
  const [restrictionAreaMode, setRestrictionAreaMode] = useState<RestrictionAreaMode>(
    pickInitialRestrictionAreaMode,
  );
  const [disclaimerOpen, setDisclaimerOpen] = useState(
    () => !hasPopupCookie(DISCLAIMER_COOKIE),
  );
  const [newsletterOpen, setNewsletterOpen] = useState(
    () => !disclaimerOpen && !newsletterAlreadyPrompted(),
  );
  const [aboutOpen, setAboutOpen] = useState(false);
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [densityMode, setDensityMode] = useState(false);
  const [discoverOpen, setDiscoverOpen] = useState(Boolean(initialPath.collection));
  const [discoverPeek, setDiscoverPeek] = useState(false);
  const [discoverPeekHeight, setDiscoverPeekHeight] = useState(0);
  const [selectedCollectionItem, selectCollectionItem] = useState<CollectionItem>();
  const viewingCollection = collectionPath !== undefined;
  const showCollectionRestrictionControls = restrictionAreaMode === "informative" && restrictionLayers.length > 0;
  const selectedCollectionZone = selectedCollectionItem?.id === collectionPath?.itemId
    ? selectedCollectionItem?.zone : undefined;

  function closeNewsletter() {
    setPopupCookie(NEWSLETTER_COOKIE);
    setNewsletterOpen(false);
  }

  useEffect(() => {
    writeMapPath(country, collectionPath, lang, true);
  }, [country, collectionPath, lang]);

  useEffect(() => {
    function restorePath() {
      const path = readMapPath(window.location.pathname);
      manualCountryRef.current = true;
      if (path.lang) setLang(path.lang);
      if (path.country && path.country !== country) {
        setCountry(path.country);
        setEnabledRestrictions([]);
        setRestrictionLayers([]);
      }
      setLocationView(undefined);
      if (!path.collection?.itemId) selectCollectionItem(undefined);
      if (path.collection) setSheetOpen(false);
      setCollectionPath(path.collection);
      setDiscoverOpen(Boolean(path.collection));
    }
    window.addEventListener("popstate", restorePath);
    return () => window.removeEventListener("popstate", restorePath);
  }, [country, setLang]);

  const navigateCollection = useCallback((path?: CollectionPath) => {
    if (path) {
      manualCountryRef.current = true;
      setSheetOpen(false);
    }
    if (!path?.itemId) selectCollectionItem(undefined);
    writeMapPath(country, path, lang);
    setCollectionPath(path);
  }, [country, lang]);

  function closeDiscover() {
    navigateCollection();
    setDiscoverOpen(false);
    setDiscoverPeek(false);
    setDiscoverPeekHeight(0);
  }

  const handleDiscoverPeekChange = useCallback((peeking: boolean, height?: number) => {
    setDiscoverPeek(peeking);
    setDiscoverPeekHeight(peeking ? height ?? 0 : 0);
  }, []);

  const handleError = useCallback((message: string) => {
    setError((previous) => ({ id: (previous?.id ?? 0) + 1, message }));
  }, []);

  useEffect(() => {
    tRef.current = t;
  }, [t]);

  useEffect(() => {
    const controller = new AbortController();
    fetchRestrictionLayers(country, controller.signal)
      .then((layers) => {
        setRestrictionLayers(layers);
        setEnabledRestrictions(layers.map((layer) => layer.id));
      })
      .catch((error) => {
        if (error.name !== "AbortError") handleError(tRef.current("error", { detail: error.detail ?? String(error) }));
      });
    return () => controller.abort();
  }, [country, handleError]);

  useEffect(() => {
    const catalogController = new AbortController();
    let detectionController: AbortController | undefined;
    let detectionTimeout: number | undefined;

    fetchCountries(catalogController.signal)
      .then(async (available) => {
        if (catalogController.signal.aborted) return;
        setCountries(available);
        if (manualCountryRef.current) return;
        if (initialPath.collection || available.some((entry) => entry.id === linkedCountry)) return;
        const saved = readSavedCountry(available);
        if (saved) {
          setCountry(saved);
          return;
        }
        setCountry("spain");
        clearSavedCountry();
        detectionController = new AbortController();
        detectionTimeout = window.setTimeout(() => detectionController?.abort(), 2_000);
        const detected = await detectCountry(available, detectionController.signal);
        if (detected && !catalogController.signal.aborted && !manualCountryRef.current) setCountry(detected);
      })
      .catch((error) => {
        if (error.name !== "AbortError") {
          handleError(tRef.current("error", { detail: String(error) }));
        }
      })
      .finally(() => {
        if (detectionTimeout !== undefined) window.clearTimeout(detectionTimeout);
      });

    return () => {
      catalogController.abort();
      detectionController?.abort();
      if (detectionTimeout !== undefined) window.clearTimeout(detectionTimeout);
    };
  }, [handleError, initialPath, linkedCountry]);

  const handleCountryChange = useCallback((next: string) => {
    manualCountryRef.current = true;
    clearLinkedViewport();
    setLocationView(undefined);
    saveCountry(next);
    writeMapPath(next, undefined, lang);
    setCollectionPath(undefined);
    selectCollectionItem(undefined);
    setCountry(next);
    setEnabledRestrictions([]);
    setRestrictionLayers([]);
  }, [lang]);

  function findMe() {
    const geolocation = navigator.geolocation;
    if (!geolocation) {
      handleError(t("locationUnavailable"));
      return;
    }
    setLocating(true);
    geolocation.getCurrentPosition(
      ({ coords: { latitude, longitude } }) => {
        setLocating(false);
        manualCountryRef.current = true;
        clearLinkedViewport();
        setLocationView({ center: [latitude, longitude], zoom: LOCATION_ZOOM });
      },
      (error) => {
        setLocating(false);
        handleError(tRef.current(error.code === 1 ? "locationDenied" : "locationUnavailable"));
      },
      { timeout: 10_000 },
    );
  }

  const countryEntry = countries.find((entry) => entry.id === country);
  const countryBounds = countryEntry?.bounds_lonlat;
  const countryName = countryEntry?.display_name ?? country
    .replace(/[_-]+/g, " ")
    .replace(/\b[a-z]/g, (letter) => letter.toUpperCase());

  useEffect(() => {
    if (!selectedCollectionZone || !collectionPath?.itemId) return;
    const [lng, lat] = selectedCollectionZone.properties.center;
    const related = selectedCollectionZone.properties.related_features?.features;
    const water = related?.find(({ properties }) => properties.kind === "bathing_site")
      ?? related?.find(({ properties }) => properties.kind === "surface_water");
    if (water?.geometry.type === "Point") {
      const [waterLng, waterLat] = water.geometry.coordinates;
      mapRef.current?.fitBounds([[lat, lng], [waterLat, waterLng]], {
        padding: [40, 40], maxZoom: RIVER_OVERLAY_ZOOM, animate: false,
      });
      return;
    }
    const zoom = selectedCollectionZone.properties.related_features?.features.length
      ? RIVER_OVERLAY_ZOOM
      : DENSITY_MAX_ZOOM + 1;
    mapRef.current?.setView([lat, lng], zoom, { animate: false });
  }, [selectedCollectionZone, collectionPath, countryBounds]);

  const handleViewportChange = useCallback((map: L.Map) => {
    mapRef.current = map;
  }, []);

  const canApply =
    draftLengthRange[0] !== appliedLengthRange[0] ||
    draftLengthRange[1] !== appliedLengthRange[1] ||
    draftMinExposure !== appliedMinExposure;

  const handleApply = useCallback(() => {
    setAppliedLengthRange(draftLengthRange);
    setAppliedMinExposure(draftMinExposure);
    setSheetOpen(false);
    capture("filters_applied", {
      min_len: draftLengthRange[0],
      max_len: draftLengthRange[1],
      min_exposure: draftMinExposure,
    });
  }, [draftLengthRange, draftMinExposure]);

  const clearCollectionItem = useCallback(() => {
    if (collectionPath?.itemId) {
      navigateCollection({ kind: collectionPath.kind, region: collectionPath.region });
    }
  }, [collectionPath, navigateCollection]);

  const handleEnabledRestrictionsChange = useCallback((next: string[]) => {
    if (restrictionAreaMode === "exclude") clearCollectionItem();
    setEnabledRestrictions((previous) => {
      const before = new Set(previous);
      const after = new Set(next);
      for (const layer of next) {
        if (!before.has(layer)) capture("restriction_layer_toggled", { layer, enabled: true });
      }
      for (const layer of previous) {
        if (!after.has(layer)) capture("restriction_layer_toggled", { layer, enabled: false });
      }
      return next;
    });
  }, [clearCollectionItem, restrictionAreaMode]);

  const handleRestrictionAreaModeChange = useCallback((mode: RestrictionAreaMode) => {
    if (enabledRestrictions.length) clearCollectionItem();
    setRestrictionAreaMode(mode);
    if (mode === "exclude") setSheetOpen(false);
    try {
      window.localStorage.setItem("restrictionAreaMode", mode);
    } catch {
      // Ignore unavailable storage.
    }
  }, [clearCollectionItem, enabledRestrictions.length]);

  const filters = (
    <FilterControls
      lengthRange={draftLengthRange}
      minExposure={draftMinExposure}
      showAnchors={showAnchors}
      canApply={canApply}
      onLengthRangeChange={setDraftLengthRange}
      onMinExposureChange={setDraftMinExposure}
      onShowAnchorsChange={setShowAnchors}
      onApply={handleApply}
    />
  );

  const restrictions = (
    <RestrictionLayerControls
      layers={restrictionLayers}
      enabled={enabledRestrictions}
      country={country}
      onEnabledChange={handleEnabledRestrictionsChange}
    />
  );

  const legend = <RestrictionLegend layers={restrictionLayers} enabled={enabledRestrictions} />;

  const summary = useMemo(
    () =>
      t("filterSummary", {
        min: appliedLengthRange[0],
        max: appliedLengthRange[1],
        exp: appliedMinExposure,
      }),
    [t, appliedLengthRange, appliedMinExposure],
  );

  return (
    <>
      <AppShell
        heading={viewingCollection ? undefined : t("mapHeading", { name: countryName })}
        directory={(
          <CrawlDirectory
            countries={countries}
            onCountryNavigate={handleCountryChange}
            onCollectionNavigate={(nextCountry, collection) => {
              if (nextCountry !== country) handleCountryChange(nextCountry);
              navigateCollection({ kind: collection.kind, region: collection.region });
              setDiscoverOpen(true);
            }}
          />
        )}
        map={
          <MapView
            minLen={appliedLengthRange[0]}
            maxLen={appliedLengthRange[1]}
            minExposure={appliedMinExposure}
            country={country}
            countryBounds={countryBounds}
            locationView={locationView}
            selectedCollectionZone={selectedCollectionZone}
            viewingCollection={viewingCollection}
            collectionPath={collectionPath}
            onNavigateCollection={navigateCollection}
            discoverOpen={discoverOpen}
            discoverPeek={discoverPeek}
            desktopFilters={(!viewingCollection || showCollectionRestrictionControls) && (
              <FiltersPanel
                filters={viewingCollection ? undefined : filters}
                restrictions={restrictions}
              />
            )}
            onFindMe={findMe}
            locating={locating}
            showAnchors={!viewingCollection && showAnchors}
            restrictionAreaMode={restrictionAreaMode}
            enabledRestrictions={enabledRestrictions}
            restrictionLayers={restrictionLayers}
            onViewportChange={handleViewportChange}
            onError={handleError}
            onDensityModeChange={setDensityMode}
          />
        }
        sidebar={discoverOpen && (
          <DiscoverControl
            country={country}
            restrictionLayers={restrictionLayers}
            excludedLayers={restrictionAreaMode === "exclude" ? enabledRestrictions : []}
            path={collectionPath}
            onNavigate={navigateCollection}
            onClose={closeDiscover}
            onSelect={selectCollectionItem}
            onPeekChange={handleDiscoverPeekChange}
          />
        )}
        chrome={
          <MapChrome
            viewingCollection={viewingCollection}
            summary={summary}
            caveat={t("caveat")}
            legend={legend}
            filters={filters}
            restrictions={restrictions}
            showCollectionRestrictionControls={showCollectionRestrictionControls}
            errorMessage={error?.message ?? ""}
            errorEventId={error?.id ?? 0}
            densityMode={densityMode}
            sheetOpen={sheetOpen}
            onSheetOpenChange={setSheetOpen}
            onAbout={() => setAboutOpen(true)}
            discoverOpen={discoverOpen}
            discoverPeek={discoverPeek}
            discoverPeekHeight={discoverPeekHeight}
            onDiscoverToggle={() => setDiscoverOpen(true)}
            countries={countries}
            country={country}
            onCountryChange={handleCountryChange}
            onFeedback={() => setFeedbackOpen(true)}
            onNewsletter={() => setNewsletterOpen(true)}
            restrictionAreaMode={restrictionAreaMode}
            onRestrictionAreaModeChange={handleRestrictionAreaModeChange}
            onErrorDismiss={(eventId) =>
              setError((current) => (current?.id === eventId ? null : current))
            }
          />
        }
      />
      <AboutDialog open={aboutOpen} onOpenChange={setAboutOpen} country={country} />
      <FeedbackDialog open={feedbackOpen} onOpenChange={setFeedbackOpen} />
      <SafetyDisclaimerDialog
        open={disclaimerOpen}
        onAccept={() => {
          setPopupCookie(DISCLAIMER_COOKIE);
          setDisclaimerOpen(false);
          if (!newsletterAlreadyPrompted()) setNewsletterOpen(true);
        }}
        countries={countries}
        country={country}
        onCountryChange={handleCountryChange}
      />
      <NewsletterDialog
        open={newsletterOpen}
        onClose={closeNewsletter}
        onSubscribed={() => setPopupCookie(NEWSLETTER_COOKIE)}
        onDismissForever={closeNewsletter}
      />
    </>
  );
}
