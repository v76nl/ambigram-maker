import { useState, useCallback, useMemo } from "react";
import type { ParsedAmbigramConfig } from "../utils/configParser";
import type { BrushAngle, ThinningMethod, WarpMethod } from "../services/api";

export interface AmbigramParams {
  // ベクター
  blendRatio: number;
  highlightMode: boolean;
  // モルフォロジー (手法A)
  dilationSize: number;
  // スケルトン (手法B)
  strokeThickness: number;
  brushStyle: "calligraphic" | "uniform";
  brushAngle: BrushAngle;
  strokeTaper: number;
  strokeModulation: boolean;
  speckSize: number;
  thinningMethod: ThinningMethod;
  strokeGap: number;
  // 共通 (手法A/B)
  diffBlend: number;
  preBold: number;
  snapStrength: number;
  warpMethod: WarpMethod;
  // ビットマップ
  blendWeight: number;
  smoothness: number;
  thresholdVal: number;
  // Gemini AI
  apiKey: string;
  stylePrompt: string;
}

// 細線化の方式ごとの、点の除去の初期値。
// Zhang-Suen とそれをもとにした方式では断片がほとんど出ず、短い線の両端も削られて文字の点まで消えやすいため、除去しない
export const DEFAULT_SPECK_SIZE: Record<ThinningMethod, number> = {
  zhang_suen: 0,
  separated: 0,
  morphological: 0.7,
};

export const DEFAULT_STROKE_GAP = 1.5;

/** 細線化の方式を切り替えたあとの、点の除去の値。初期値のままなら新しい方式の初期値にし、手動で調整した値は変えない */
export function speckSizeAfterSwitch(current: number, from: ThinningMethod, to: ThinningMethod): number {
  return current === DEFAULT_SPECK_SIZE[from] ? DEFAULT_SPECK_SIZE[to] : current;
}

export function useAmbigramParams() {
  const [blendRatio, setBlendRatio] = useState<number>(0.5);
  const [highlightMode, setHighlightMode] = useState<boolean>(false);
  const [dilationSize, setDilationSize] = useState<number>(11);
  const [strokeThickness, setStrokeThickness] = useState<number>(15);
  const [brushStyle, setBrushStyle] = useState<"calligraphic" | "uniform">("calligraphic");
  // 新規の生成は右下がり。角度の記録がない保存済み設定は、以前の右上がりで復元する
  const [brushAngle, setBrushAngle] = useState<BrushAngle>(135);
  const [strokeTaper, setStrokeTaper] = useState<number>(0);
  const [strokeModulation, setStrokeModulation] = useState<boolean>(true);
  // 記録がない保存済み設定は、点を取り除かずに復元する
  const [speckSize, setSpeckSize] = useState<number>(DEFAULT_SPECK_SIZE.morphological);
  // Zhang-Suen は別々の画がつながって網目のように見えやすいため、初期値は従来方式とする
  const [thinningMethod, setThinningMethod] = useState<ThinningMethod>("morphological");
  const [strokeGap, setStrokeGap] = useState<number>(DEFAULT_STROKE_GAP);
  const [diffBlend, setDiffBlend] = useState<number>(0.35);
  const [preBold, setPreBold] = useState<number>(4);
  const [snapStrength, setSnapStrength] = useState<number>(0.75);
  // 新規の生成は薄板スプライン。方式の記録がない保存済み設定は従来方式で復元する
  const [warpMethod, setWarpMethod] = useState<WarpMethod>("tps");
  const [blendWeight, setBlendWeight] = useState<number>(0.65);
  const [smoothness, setSmoothness] = useState<number>(7);
  const [thresholdVal, setThresholdVal] = useState<number>(110);
  const [apiKey, setApiKey] = useState<string>("");
  const [stylePrompt, setStylePrompt] = useState<string>(
    "minimalist black calligraphy on pure white background, sharp vector aesthetic"
  );

  const changeThinningMethod = useCallback(
    (method: ThinningMethod) => {
      setThinningMethod(method);
      setSpeckSize((current) => speckSizeAfterSwitch(current, thinningMethod, method));
    },
    [thinningMethod]
  );

  const applyImportedConfig = useCallback((config: ParsedAmbigramConfig) => {
    const p = config.parameters;
    if (p.blendRatio !== undefined) setBlendRatio(p.blendRatio);
    if (p.highlightMode !== undefined) setHighlightMode(p.highlightMode);
    if (p.dilationSize !== undefined) setDilationSize(p.dilationSize);
    if (p.strokeThickness !== undefined) setStrokeThickness(p.strokeThickness);
    if (p.brushStyle) setBrushStyle(p.brushStyle);
    setBrushAngle(p.brushAngle ?? 45);
    setStrokeTaper(p.strokeTaper ?? 0);
    if (p.strokeModulation !== undefined) setStrokeModulation(p.strokeModulation);
    setSpeckSize(p.speckSize ?? 0);
    setThinningMethod(p.thinningMethod ?? "morphological");
    setStrokeGap(p.strokeGap ?? DEFAULT_STROKE_GAP);
    if (p.diffBlend !== undefined) setDiffBlend(p.diffBlend);
    if (p.preBold !== undefined) setPreBold(p.preBold);
    if (p.snapStrength !== undefined) setSnapStrength(p.snapStrength);
    else if (p.enableSnap !== undefined) setSnapStrength(p.enableSnap ? 0.75 : 0.0);
    setWarpMethod(p.warpMethod ?? "gaussian");
    if (p.blendWeight !== undefined) setBlendWeight(p.blendWeight);
    if (p.smoothness !== undefined) setSmoothness(p.smoothness);
    if (p.thresholdVal !== undefined) setThresholdVal(p.thresholdVal);
  }, []);

  const params: AmbigramParams = useMemo(
    () => ({
      blendRatio,
      highlightMode,
      dilationSize,
      strokeThickness,
      brushStyle,
      brushAngle,
      strokeTaper,
      strokeModulation,
      speckSize,
      thinningMethod,
      strokeGap,
      diffBlend,
      preBold,
      snapStrength,
      warpMethod,
      blendWeight,
      smoothness,
      thresholdVal,
      apiKey,
      stylePrompt,
    }),
    [
      blendRatio,
      highlightMode,
      dilationSize,
      strokeThickness,
      brushStyle,
      brushAngle,
      strokeTaper,
      strokeModulation,
      speckSize,
      thinningMethod,
      strokeGap,
      diffBlend,
      preBold,
      snapStrength,
      warpMethod,
      blendWeight,
      smoothness,
      thresholdVal,
      apiKey,
      stylePrompt,
    ]
  );

  return {
    params,
    setBlendRatio,
    setHighlightMode,
    setDilationSize,
    setStrokeThickness,
    setBrushStyle,
    setBrushAngle,
    setStrokeTaper,
    setStrokeModulation,
    setSpeckSize,
    setThinningMethod: changeThinningMethod,
    setStrokeGap,
    setDiffBlend,
    setPreBold,
    setSnapStrength,
    setWarpMethod,
    setBlendWeight,
    setSmoothness,
    setThresholdVal,
    setApiKey,
    setStylePrompt,
    applyImportedConfig,
  };
}
