import { Crosshair, Loader2, Minus, Plus } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface ZoomControlsProps {
  onFindMe?: () => void;
  locating?: boolean;
  belowPlaceSearch?: boolean;
  hiddenOnMobile?: boolean;
  onZoomIn: () => void;
  onZoomOut: () => void;
}

const BUTTON =
  "flex h-[38px] w-[38px] items-center justify-center text-foreground transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring md:h-9 md:w-9";

export function ZoomControls({
  onZoomIn,
  onZoomOut,
  onFindMe,
  locating,
  belowPlaceSearch,
  hiddenOnMobile = false,
}: ZoomControlsProps) {
  const { t } = useI18n();

  return (
    <div className={cn(
      "absolute left-3 z-[1000] flex-col overflow-hidden rounded-[10px] bg-card shadow-zoom md:bottom-10 md:left-auto md:right-4 md:top-auto md:flex",
      hiddenOnMobile ? "hidden" : "flex",
      belowPlaceSearch ? "top-[126px]" : "top-[78px]",
    )}>
      <button type="button" aria-label={t("zoomIn")} onClick={onZoomIn} className={BUTTON}>
        <Plus className="h-4 w-4" aria-hidden />
      </button>
      <span aria-hidden className="h-px bg-hairline" />
      <button type="button" aria-label={t("zoomOut")} onClick={onZoomOut} className={BUTTON}>
        <Minus className="h-4 w-4" aria-hidden />
      </button>
      {onFindMe && (
        <>
          <span aria-hidden className="h-px bg-hairline" />
          <button
            type="button"
            aria-label={t("findMe")}
            title={t("findMe")}
            aria-busy={locating}
            disabled={locating}
            onClick={onFindMe}
            className={`${BUTTON} disabled:opacity-60`}
          >
            {locating ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
            ) : (
              <Crosshair className="h-4 w-4" aria-hidden />
            )}
          </button>
        </>
      )}
    </div>
  );
}
