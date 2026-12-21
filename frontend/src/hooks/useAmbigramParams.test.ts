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
  it("follows the default of the thinning method", () => {
    const { result } = renderHook(() => useAmbigramParams());
    expect(result.current.params.speckSize).toBe(0.7);
    act(() => result.current.setThinningMethod("zhang_suen"));
    expect(result.current.params.speckSize).toBe(0);
    act(() => result.current.setThinningMethod("morphological"));
    expect(result.current.params.speckSize).toBe(0.7);
  });

  it("keeps a manually adjusted value when the thinning method changes", () => {
    const { result } = renderHook(() => useAmbigramParams());
    act(() => result.current.setSpeckSize(1.2));
    act(() => result.current.setThinningMethod("zhang_suen"));
    expect(result.current.params.speckSize).toBe(1.2);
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

describe("useAmbigramParams thinning method", () => {
  it("uses the morphological skeleton for new work", () => {
    const { result } = renderHook(() => useAmbigramParams());
    expect(result.current.params.thinningMethod).toBe("morphological");
  });

  it("restores old configs without a thinning method with the previous method", () => {
    const { result } = renderHook(() => useAmbigramParams());
    act(() => result.current.setThinningMethod("zhang_suen"));
    act(() => result.current.applyImportedConfig(config({})));
    expect(result.current.params.thinningMethod).toBe("morphological");
  });
});

describe("useAmbigramParams brush angle", () => {
  it("新しい作品は右下がり、記録のない保存済み設定は以前の右上がりにする", () => {
    const { result } = renderHook(() => useAmbigramParams());
    expect(result.current.params.brushAngle).toBe(135);
    act(() => result.current.applyImportedConfig(config({})));
    expect(result.current.params.brushAngle).toBe(45);
    act(() => result.current.applyImportedConfig(config({ brushAngle: 135 })));
    expect(result.current.params.brushAngle).toBe(135);
  });
});

describe("useAmbigramParams stroke taper", () => {
  it("初期値は細くしない。記録のない保存済み設定を読み込むと0に戻る", () => {
    const { result } = renderHook(() => useAmbigramParams());
    expect(result.current.params.strokeTaper).toBe(0);
    act(() => result.current.applyImportedConfig(config({ strokeTaper: 0.7 })));
    expect(result.current.params.strokeTaper).toBe(0.7);
    act(() => result.current.applyImportedConfig(config({})));
    expect(result.current.params.strokeTaper).toBe(0);
  });
});
