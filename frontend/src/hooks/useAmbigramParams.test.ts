import { describe, it, expect } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useAmbigramParams } from "./useAmbigramParams";
import type { ParsedAmbigramConfig } from "../utils/configParser";

const config = (parameters: ParsedAmbigramConfig["parameters"]): ParsedAmbigramConfig => ({
  word: "長寿",
  engine: "skeleton",
  font: "zen_maru",
  offsets: null,
  parameters,
});

describe("useAmbigramParams warp method", () => {
  it("uses TPS for new work", () => {
    const { result } = renderHook(() => useAmbigramParams());
    expect(result.current.params.warpMethod).toBe("tps");
  });

  it("restores old configs without a warp method with the previous method", () => {
    const { result } = renderHook(() => useAmbigramParams());
    act(() => result.current.applyImportedConfig(config({ snapStrength: 0.75 })));
    expect(result.current.params.warpMethod).toBe("gaussian");
  });

  it("restores the saved warp method", () => {
    const { result } = renderHook(() => useAmbigramParams());
    act(() => result.current.applyImportedConfig(config({ warpMethod: "gaussian" })));
    act(() => result.current.applyImportedConfig(config({ warpMethod: "tps" })));
    expect(result.current.params.warpMethod).toBe("tps");
  });
});

describe("useAmbigramParams speck size", () => {
  it("removes specks from new work", () => {
    const { result } = renderHook(() => useAmbigramParams());
    expect(result.current.params.speckSize).toBe(0.7);
  });

  it("keeps specks in old configs saved without a speck size", () => {
    const { result } = renderHook(() => useAmbigramParams());
    act(() => result.current.applyImportedConfig(config({})));
    expect(result.current.params.speckSize).toBe(0);
  });

  it("restores the saved speck size", () => {
    const { result } = renderHook(() => useAmbigramParams());
    act(() => result.current.applyImportedConfig(config({ speckSize: 1.2 })));
    expect(result.current.params.speckSize).toBe(1.2);
  });
});
