import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ThinningCompare } from "./ThinningCompare";

const base = {
  onToggle: vi.fn(),
  images: { morphological: "data:a", zhang_suen: "data:b", separated: "data:c" },
  selected: "morphological" as const,
  onSelect: vi.fn(),
  isLoading: false,
  failed: false,
  onRetry: vi.fn(),
};

describe("ThinningCompare", () => {
  it("閉じている間は絵を出さない", () => {
    render(<ThinningCompare {...base} isOpen={false} />);
    expect(screen.queryAllByRole("radio")).toHaveLength(0);
  });

  it("3方式を並べ、クリックした方式を選ぶ", () => {
    const onSelect = vi.fn();
    render(<ThinningCompare {...base} isOpen onSelect={onSelect} />);
    expect(screen.getAllByRole("img")).toHaveLength(3);
    expect(screen.getByRole("radio", { name: /従来/ }).getAttribute("aria-checked")).toBe("true");
    fireEvent.click(screen.getByRole("radio", { name: /画を離す/ }));
    expect(onSelect).toHaveBeenCalledWith("separated");
  });

  it("失敗したら、もう一度試せる", () => {
    const onRetry = vi.fn();
    render(<ThinningCompare {...base} isOpen images={{}} failed onRetry={onRetry} />);
    fireEvent.click(screen.getByText("もう一度試す"));
    expect(onRetry).toHaveBeenCalled();
  });
});
