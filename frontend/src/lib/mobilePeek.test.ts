import { describe, expect, it } from "vitest";
import {
  PEEK_COLLAPSE_PX,
  peekDragHeight,
  shouldSnapCollapsed,
} from "./mobilePeek";

describe("mobile peek snapping", () => {
  it("collapses after a downward drag past the threshold or a downward flick", () => {
    expect(shouldSnapCollapsed(false, PEEK_COLLAPSE_PX, 0)).toBe(true);
    expect(shouldSnapCollapsed(false, 20, 0.5)).toBe(true);
    expect(shouldSnapCollapsed(false, 20, 0.1)).toBe(false);
  });

  it("expands after an upward drag past the threshold or an upward flick", () => {
    expect(shouldSnapCollapsed(true, -PEEK_COLLAPSE_PX, 0)).toBe(false);
    expect(shouldSnapCollapsed(true, -20, -0.5)).toBe(false);
    expect(shouldSnapCollapsed(true, -20, -0.1)).toBe(true);
  });

  it("clamps the live drag height between the peek bar and the expanded card", () => {
    expect(peekDragHeight(false, 600, 136, 80)).toBe(520);
    expect(peekDragHeight(false, 600, 136, 800)).toBe(136);
    expect(peekDragHeight(true, 600, 136, -120)).toBe(256);
    expect(peekDragHeight(true, 600, 136, 40)).toBe(136);
  });
});
