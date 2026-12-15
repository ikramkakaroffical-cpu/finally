import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(() => {
  cleanup();
});

// jsdom has no canvas: replace Lightweight Charts with a recording fake.
vi.mock("lightweight-charts", () => {
  const makeSeries = () => ({ setData: vi.fn(), update: vi.fn() });
  const createChart = vi.fn(() => ({
    addAreaSeries: vi.fn(makeSeries),
    addLineSeries: vi.fn(makeSeries),
    timeScale: () => ({ fitContent: vi.fn() }),
    remove: vi.fn(),
  }));
  return {
    createChart,
    ColorType: { Solid: "solid" },
    CrosshairMode: { Normal: 0 },
  };
});

if (!("ResizeObserver" in globalThis)) {
  (globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}
