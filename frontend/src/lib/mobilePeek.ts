export const MOBILE_PEEK_QUERY = "(max-width: 767px)";
export const PEEK_COLLAPSE_PX = 64;
export const PEEK_FLICK_PX_PER_MS = 0.45;
export const PEEK_DRAG_START_PX = 8;
export const PEEK_BAR_PX = 136;

export function isMobilePeekViewport(): boolean {
  if (typeof window === "undefined") return false;
  if (typeof window.matchMedia === "function") {
    return window.matchMedia(MOBILE_PEEK_QUERY).matches;
  }
  return window.innerWidth < 768;
}

export function peekDragHeight(
  collapsed: boolean,
  expandedPx: number,
  peekPx: number,
  dragOffset: number,
): number {
  const start = collapsed ? peekPx : expandedPx;
  return Math.min(expandedPx, Math.max(peekPx, start - dragOffset));
}

export function shouldSnapCollapsed(
  collapsed: boolean,
  dragOffset: number,
  velocityPxPerMs: number,
): boolean {
  if (collapsed) {
    if (dragOffset <= -PEEK_COLLAPSE_PX || velocityPxPerMs <= -PEEK_FLICK_PX_PER_MS) {
      return false;
    }
    return true;
  }
  if (dragOffset >= PEEK_COLLAPSE_PX || velocityPxPerMs >= PEEK_FLICK_PX_PER_MS) {
    return true;
  }
  return false;
}
