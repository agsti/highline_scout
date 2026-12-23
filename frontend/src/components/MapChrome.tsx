import type { ReactNode } from "react";
import { CaveatChip } from "./CaveatChip";
import { DiscoverTrigger } from "./DiscoverControl";
import { ErrorToast } from "./ErrorToast";
import { FilterPill } from "./FilterPill";
import { FloatingNav } from "./FloatingNav";
import { LineChanceMeter } from "./LineChanceMeter";
import { MobileControlSheet } from "./MobileControlSheet";
import { ZoomHintToast } from "./ZoomHintToast";
import type { RestrictionAreaMode } from "@/types/highliner";
import type { CountryEntry } from "@/types/highliner";

interface MapChromeProps {
  viewingCollection: boolean;
  summary: string;
  caveat: string;
  legend: ReactNode;
  filters: ReactNode;
  restrictions: ReactNode;
  showCollectionRestrictionControls: boolean;
  errorMessage: string;
  errorEventId: number;
  densityMode: boolean;
  sheetOpen: boolean;
  onSheetOpenChange: (open: boolean) => void;
  onAbout: () => void;
  discoverOpen: boolean;
  discoverPeek?: boolean;
  discoverPeekHeight?: number;
  onDiscoverToggle: () => void;
  countries?: CountryEntry[];
  country?: string;
  onCountryChange?: (country: string) => void;
  onFeedback: () => void;
  onNewsletter: () => void;
  restrictionAreaMode: RestrictionAreaMode;
  onRestrictionAreaModeChange: (mode: RestrictionAreaMode) => void;
  onErrorDismiss: (eventId: number) => void;
}

export function MapChrome(props: MapChromeProps) {
  return (
    <>
      <FloatingNav
        onAbout={props.onAbout}
        countries={props.countries ?? []}
        country={props.country ?? "spain"}
        onCountryChange={props.onCountryChange ?? (() => {})}
        onFeedback={props.onFeedback}
        onNewsletter={props.onNewsletter}
        restrictionAreaMode={props.restrictionAreaMode}
        onRestrictionAreaModeChange={props.onRestrictionAreaModeChange}
      />
      {!props.discoverOpen && (
        <DiscoverTrigger open={false} onToggle={props.onDiscoverToggle} />
      )}
      <CaveatChip />
      <ZoomHintToast active={!props.discoverOpen && !props.viewingCollection && props.densityMode} />
      <ErrorToast
        message={props.errorMessage}
        eventId={props.errorEventId}
        onDismiss={props.onErrorDismiss}
      />

      {!props.viewingCollection && props.densityMode && (
        <div className="pointer-events-none absolute bottom-3 left-1/2 z-[1000] hidden -translate-x-1/2 md:block">
          <LineChanceMeter />
        </div>
      )}

      {(!props.discoverOpen || props.viewingCollection || props.discoverPeek) && (!props.viewingCollection || props.showCollectionRestrictionControls) && (
        <>
          <div
            className={`pointer-events-none absolute inset-x-3 z-[1000] flex flex-col items-center gap-2 md:hidden ${
              props.discoverPeek ? "" : "bottom-6"
            }`}
            style={props.discoverPeek
              ? { bottom: `calc(${Math.max(props.discoverPeekHeight ?? 0, 136)}px + 0.75rem)` }
              : undefined}
          >
            {props.legend}
            {!props.viewingCollection && props.densityMode && <LineChanceMeter />}
            <div className="mt-2">
              <FilterPill
                summary={props.viewingCollection ? undefined : props.summary}
                onClick={() => props.onSheetOpenChange(true)}
              />
            </div>
          </div>

          <MobileControlSheet
            filters={props.viewingCollection ? undefined : props.filters}
            restrictions={props.restrictions}
            caveat={props.caveat}
            open={props.sheetOpen}
            onOpenChange={props.onSheetOpenChange}
          />
        </>
      )}
    </>
  );
}
