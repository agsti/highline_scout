import {
  useCallback, useEffect, useRef, useState,
  type PointerEvent as ReactPointerEvent,
} from "react";
import {
  isMobilePeekViewport,
  MOBILE_PEEK_QUERY,
  PEEK_BAR_PX,
  PEEK_DRAG_START_PX,
  peekDragHeight,
  shouldSnapCollapsed,
} from "@/lib/mobilePeek";

interface DragSession {
  pointerId: number;
  startY: number;
  startTime: number;
  moved: boolean;
}

export function useMobilePeek(resetKey: string) {
  const [mobile, setMobile] = useState(isMobilePeekViewport);
  const [collapsed, setCollapsed] = useState(false);
  const [dragHeight, setDragHeight] = useState<number>();
  const sheetRef = useRef<HTMLElement>(null);
  const dragRef = useRef<DragSession | null>(null);
  const collapsedRef = useRef(collapsed);
  const expandedHeightRef = useRef(0);
  const suppressClickRef = useRef(false);
  collapsedRef.current = collapsed;

  useEffect(() => {
    const media = typeof window.matchMedia === "function"
      ? window.matchMedia(MOBILE_PEEK_QUERY)
      : undefined;
    const update = () => setMobile(isMobilePeekViewport());
    update();
    media?.addEventListener("change", update);
    window.addEventListener("resize", update);
    return () => {
      media?.removeEventListener("change", update);
      window.removeEventListener("resize", update);
    };
  }, []);

  useEffect(() => {
    setCollapsed(false);
    setDragHeight(undefined);
  }, [resetKey]);

  useEffect(() => {
    if (!mobile) {
      setCollapsed(false);
      setDragHeight(undefined);
    }
  }, [mobile]);

  const peeking = mobile && collapsed;

  const onPointerDown = useCallback((event: ReactPointerEvent<HTMLElement>) => {
    if (!mobile || event.button > 0) return;
    const target = event.target as HTMLElement;
    if (target.closest("[data-peek-ignore]")) return;
    suppressClickRef.current = false;
    dragRef.current = {
      pointerId: event.pointerId,
      startY: event.clientY,
      startTime: event.timeStamp,
      moved: false,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
    event.stopPropagation();
    if (!collapsedRef.current) {
      expandedHeightRef.current = sheetRef.current?.getBoundingClientRect().height ?? 0;
    }
  }, [mobile]);

  const onPointerMove = useCallback((event: ReactPointerEvent<HTMLElement>) => {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const dragOffset = event.clientY - drag.startY;
    if (Math.abs(dragOffset) >= PEEK_DRAG_START_PX) drag.moved = true;
    if (!drag.moved) return;
    event.preventDefault();
    event.stopPropagation();
    const measuredSheet = sheetRef.current?.getBoundingClientRect().height || 0;
    const peekPx = collapsedRef.current
      ? Math.max(PEEK_BAR_PX, measuredSheet)
      : PEEK_BAR_PX;
    const measuredExpanded = expandedHeightRef.current
      || measuredSheet
      || 0;
    if (measuredExpanded <= peekPx) return;
    setDragHeight(peekDragHeight(
      collapsedRef.current, measuredExpanded, peekPx, dragOffset,
    ));
  }, []);

  const finishDrag = useCallback((event: ReactPointerEvent<HTMLElement>) => {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    dragRef.current = null;
    const dragOffset = event.clientY - drag.startY;
    const elapsed = Math.max(1, event.timeStamp - drag.startTime);
    const velocity = dragOffset / elapsed;
    setDragHeight(undefined);
    if (!drag.moved) return;
    suppressClickRef.current = true;
    queueMicrotask(() => {
      suppressClickRef.current = false;
    });
    setCollapsed(shouldSnapCollapsed(collapsedRef.current, dragOffset, velocity));
    event.stopPropagation();
  }, []);

  const toggle = useCallback(() => {
    if (!mobile) return;
    if (suppressClickRef.current) {
      suppressClickRef.current = false;
      return;
    }
    setCollapsed((value) => !value);
  }, [mobile]);

  const expandIfCollapsed = useCallback(() => {
    if (!mobile) return;
    if (suppressClickRef.current) {
      suppressClickRef.current = false;
      return;
    }
    setCollapsed(false);
  }, [mobile]);

  return {
    mobile,
    peeking,
    collapsed: peeking,
    dragHeight,
    sheetRef,
    toggle,
    expandIfCollapsed,
    headerHandlers: {
      onPointerDown,
      onPointerMove,
      onPointerUp: finishDrag,
      onPointerCancel: finishDrag,
    },
  };
}
