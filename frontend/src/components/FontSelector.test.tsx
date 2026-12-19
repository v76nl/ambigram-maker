import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { FontSelector } from "./FontSelector";
import type { EngineResult } from "../services/api";

describe("FontSelector Component", () => {
  const mockFonts = [
    { id: "zen_maru", name: "Zen Maru Gothic", style: "丸ゴシック", description: "標準" },
    { id: "marumonica", name: "MaruMonica", style: "丸ピクセル", description: "12x16px" },
    { id: "biz_udpgothic", name: "BIZ UDPGothic", style: "UD角ゴシック", description: "UDフォント" },
  ];

  it("renders font options correctly", () => {
    const handleFontChange = vi.fn();
    render(
      <FontSelector
        availableFonts={mockFonts}
        selectedFont="auto"
        onFontChange={handleFontChange}
        activeResult={null}
      />
    );

    expect(screen.getByText("Zen Maru Gothic")).toBeDefined();
    expect(screen.getByText("MaruMonica")).toBeDefined();
    expect(screen.getByText("BIZ UDPGothic")).toBeDefined();
  });

  it("triggers onFontChange when a font item is clicked", () => {
    const handleFontChange = vi.fn();
    render(
      <FontSelector
        availableFonts={mockFonts}
        selectedFont="zen_maru"
        onFontChange={handleFontChange}
        activeResult={null}
      />
    );

    const maruBtn = screen.getByText("MaruMonica");
    fireEvent.click(maruBtn);
    expect(handleFontChange).toHaveBeenCalledWith("marumonica");
  });

  const score = (id: string, value: number) => ({
    id, name: id, style: "", description: "", score: value,
    geometric_mean: value, min_pair_score: value, pair_scores: [], offsets: [[0, 0]] as [number, number][],
  });
  const singleFontResult = {
    details: { word: "日曜日", best_font_id: "marumonica", selected_font_id: "marumonica", font_scores: [score("marumonica", 0.5)] },
  } as unknown as EngineResult;
  const rowTexts = (container: HTMLElement) =>
    [...container.querySelectorAll("[data-font-id]")].map((el) => el.textContent);

  it("フォントを指定した結果でも、全体の順位とBESTが変わらない", () => {
    const { container } = render(
      <FontSelector
        availableFonts={mockFonts}
        selectedFont="marumonica"
        onFontChange={vi.fn()}
        activeResult={singleFontResult}
        fontRanking={{
          word: "日曜日", reading: "にちようび", best_font_id: "biz_udpgothic", best_font_name: "BIZ UDPGothic",
          font_scores: [score("biz_udpgothic", 0.7), score("zen_maru", 0.6), score("marumonica", 0.5)],
        }}
      />
    );
    expect(rowTexts(container)).toEqual([
      "#1BIZ UDPGothicBEST0.700", "#2Zen Maru Gothic0.600", "#3MaruMonica0.500",
    ]);
  });

  it("順位の取得前は、1書体だけのスコアで並べ替えない", () => {
    const { container } = render(
      <FontSelector availableFonts={mockFonts} selectedFont="marumonica" onFontChange={vi.fn()} activeResult={singleFontResult} />
    );
    expect(rowTexts(container)).toEqual(["-Zen Maru Gothic", "-MaruMonica0.500", "-BIZ UDPGothic"]);
  });
});
