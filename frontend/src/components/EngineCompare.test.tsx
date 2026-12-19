import { useState } from "react";
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { EngineCompare } from "./EngineCompare";

function Harness() {
  const [snap, setSnap] = useState(0.75);
  const noop = vi.fn();
  return (
    <EngineCompare
      activeEngine="skeleton"
      onEngineChange={noop}
      results={{}}
      dilationSize={11}
      onDilationSizeChange={noop}
      strokeThickness={15}
      onStrokeThicknessChange={noop}
      diffBlend={0.35}
      onDiffBlendChange={noop}
      snapStrength={snap}
      onSnapStrengthChange={setSnap}
      blendRatio={0.5}
      onBlendRatioChange={noop}
      blendWeight={0.65}
      onBlendWeightChange={noop}
      smoothness={7}
      onSmoothnessChange={noop}
      thresholdVal={110}
      onThresholdValChange={noop}
      apiKey=""
      onApiKeyChange={noop}
      stylePrompt=""
      onStylePromptChange={noop}
      onRegenerate={noop}
      isGenerating={false}
    />
  );
}

describe("EngineCompare snap strength", () => {
  it("動かした値のまま止まり、減らす側と増やす側の説明が分かれている", () => {
    render(<Harness />);
    const slider = screen.getByRole("slider", { name: "近接吸引の強さ" }) as HTMLInputElement;
    for (const value of ["0.3", "0", "0.9"]) {
      fireEvent.change(slider, { target: { value } });
      expect(slider.value).toBe(value);
    }
    expect(screen.getByText("原型の文字形状を維持")).toBeDefined();
    expect(screen.getByText("相手ストロークへ強く引き寄せて一体化")).toBeDefined();
  });
});
