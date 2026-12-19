import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useAmbigramParams } from "./useAmbigramParams";
import { useReadability } from "./useReadability";
import { evaluateReadability } from "../services/api";

vi.mock("../services/api", () => ({ evaluateReadability: vi.fn() }));
const evaluate = vi.mocked(evaluateReadability);

function setup(engine: string) {
  return renderHook(
    (props) => {
      const state = useAmbigramParams();
      const result = useReadability({ ...props, word: "長寿", font: "auto", customOffsets: null, params: state.params });
      return { ...state, ...result };
    },
    { initialProps: { engine, isGenerating: false } }
  );
}
const wait = () => act(() => vi.advanceTimersByTimeAsync(700));

describe("useReadability", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    evaluate.mockReset();
    evaluate.mockResolvedValue({ word: "長寿", target_text: "長寿", font_id: "klee", overall_readability: 0.1, slots: [] });
  });
  afterEach(() => vi.useRealTimers());

  it("画面の設定を渡し、設定を変えたら読み直す", async () => {
    const { result } = setup("skeleton");
    await wait();
    expect(evaluate.mock.calls[0][0]).toMatchObject({ thinningMethod: "morphological", speckSize: 0.7, warpMethod: "tps" });
    expect(result.current.currentData).not.toBeNull();
    act(() => result.current.setStrokeThickness(21));
    expect(result.current.data).not.toBeNull();
    expect(result.current.currentData).toBeNull();
    await wait();
    expect(evaluate.mock.calls[1][0]).toMatchObject({ strokeThickness: 21 });
  });

  it("対象外の手法では読ませない", async () => {
    const { result } = setup("vector");
    await wait();
    expect(evaluate).not.toHaveBeenCalled();
    expect(result.current.isLoading).toBe(false);
  });
});
