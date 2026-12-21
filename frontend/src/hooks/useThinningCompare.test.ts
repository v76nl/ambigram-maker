import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useAmbigramParams } from "./useAmbigramParams";
import { useThinningCompare } from "./useThinningCompare";
import { compareThinning } from "../services/api";
import type { EngineResult } from "../services/api";

vi.mock("../services/api", () => ({ compareThinning: vi.fn() }));
const compare = vi.mocked(compareThinning);

function setup(initial: { enabled: boolean; isGenerating: boolean; mainResult?: EngineResult | null }) {
  return renderHook(
    (props) => {
      const state = useAmbigramParams();
      const result = useThinningCompare({ mainResult: null, ...props, word: "長寿", font: "auto", customOffsets: null, params: state.params });
      return { ...state, ...result };
    },
    { initialProps: initial }
  );
}
const wait = () => act(() => vi.advanceTimersByTimeAsync(500));

describe("useThinningCompare", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    compare.mockReset();
    compare.mockResolvedValue({ cancelled: false, items: [{ thinning_method: "separated", data: "data:c" }] });
  });
  afterEach(() => vi.useRealTimers());

  it("閉じている間と、主の画像の生成中は作らない", async () => {
    const { rerender, result } = setup({ enabled: false, isGenerating: false });
    await wait();
    rerender({ enabled: true, isGenerating: true });
    await wait();
    expect(compare).not.toHaveBeenCalled();
    rerender({ enabled: true, isGenerating: false });
    await wait();
    expect(compare).toHaveBeenCalledTimes(1);
    expect(result.current.images.separated).toBe("data:c");
  });

  it("方式を切り替えただけでは作り直さず、設定を変えたら作り直す", async () => {
    const { result } = setup({ enabled: true, isGenerating: false });
    await wait();
    expect(compare.mock.calls[0][1].map((v) => v.speckSize)).toEqual([0.7, 0, 0]);
    act(() => result.current.setThinningMethod("separated"));
    await wait();
    expect(compare).toHaveBeenCalledTimes(1);
    act(() => result.current.setStrokeGap(0.8));
    await wait();
    expect(compare).toHaveBeenCalledTimes(2);
  });

  it("表示中の完成品と同じ方式の枠は、比較の生成を待たずに見せる", () => {
    const mainResult: EngineResult = {
      engine: "skeleton", type: "png", data: "data:main", details: { word: "長寿", thinning_method: "morphological" },
    };
    const { result, rerender } = setup({ enabled: true, isGenerating: false, mainResult });
    expect(result.current.images).toEqual({ morphological: "data:main" });
    rerender({ enabled: true, isGenerating: false, mainResult: { ...mainResult, details: { ...mainResult.details, word: "奥歯" } } });
    expect(result.current.images).toEqual({});
  });
});
