import { describe, it, expect } from "vitest";
import { parseAmbigramConfig } from "./configParser";

const exported = (parameters: Record<string, unknown>) => ({
  reproducibility: {
    target: { word: "長寿" },
    engine: { id: "skeleton" },
    font: { id: "zen_maru" },
    alignment: { offsets: [[-1, 0]] },
    parameters,
  },
});

describe("parseAmbigramConfig", () => {
  it("reads the warp method from an exported config", () => {
    const config = parseAmbigramConfig(exported({ snap_strength: 0.75, warp_method: "tps" }));
    expect(config.parameters.warpMethod).toBe("tps");
  });

  it("leaves the warp method empty for configs saved before it existed", () => {
    const config = parseAmbigramConfig(exported({ snap_strength: 0.75 }));
    expect(config.parameters.warpMethod).toBeUndefined();
  });

  it("reads the speck size, including zero", () => {
    expect(parseAmbigramConfig(exported({ speck_size: 0.8 })).parameters.speckSize).toBe(0.8);
    expect(parseAmbigramConfig(exported({ speck_size: 0 })).parameters.speckSize).toBe(0);
    expect(parseAmbigramConfig(exported({})).parameters.speckSize).toBeUndefined();
  });

  it("reads the stroke gap of the separated method", () => {
    const { parameters } = parseAmbigramConfig(exported({ thinning_method: "separated", stroke_gap: 0 }));
    expect(parameters.thinningMethod).toBe("separated");
    expect(parameters.strokeGap).toBe(0);
    expect(parseAmbigramConfig(exported({})).parameters.strokeGap).toBeUndefined();
  });

  it("reads the thinning method and ignores unknown ones", () => {
    expect(parseAmbigramConfig(exported({ thinning_method: "zhang_suen" })).parameters.thinningMethod).toBe("zhang_suen");
    expect(parseAmbigramConfig(exported({ thinning_method: "unknown" })).parameters.thinningMethod).toBeUndefined();
    expect(parseAmbigramConfig(exported({})).parameters.thinningMethod).toBeUndefined();
  });

  it("reads the brush angle and ignores unknown ones", () => {
    expect(parseAmbigramConfig(exported({ brush_angle: 135 })).parameters.brushAngle).toBe(135);
    expect(parseAmbigramConfig(exported({ brush_angle: 90 })).parameters.brushAngle).toBeUndefined();
    expect(parseAmbigramConfig(exported({})).parameters.brushAngle).toBeUndefined();
  });

  it("reads the stroke taper, including zero", () => {
    expect(parseAmbigramConfig(exported({ stroke_taper: 0.7 })).parameters.strokeTaper).toBe(0.7);
    expect(parseAmbigramConfig(exported({ stroke_taper: 0 })).parameters.strokeTaper).toBe(0);
    expect(parseAmbigramConfig(exported({})).parameters.strokeTaper).toBeUndefined();
  });

  it("ignores unknown warp methods", () => {
    const config = parseAmbigramConfig(exported({ warp_method: "unknown" }));
    expect(config.parameters.warpMethod).toBeUndefined();
  });
});
