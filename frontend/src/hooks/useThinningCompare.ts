import { useEffect, useMemo, useState } from "react";
import { compareThinning } from "../services/api";
import type { EngineResult, GenerateParams, ThinningMethod, ThinningVariant } from "../services/api";
import { speckSizeAfterSwitch } from "./useAmbigramParams";
import type { AmbigramParams } from "./useAmbigramParams";

export const THINNING_METHODS: ThinningMethod[] = ["morphological", "zhang_suen", "separated"];

interface Options {
  /** 比較の欄が開いているか。閉じている間は生成しない */
  enabled: boolean;
  word: string;
  font: string;
  customOffsets: [number, number][] | null;
  params: AmbigramParams;
  /** 主の画像を生成中か。終わるまで待つ */
  isGenerating: boolean;
  /** 上に大きく表示している完成品。同じ方式の枠は、比較の生成を待たずにこれを見せる */
  mainResult: EngineResult | null;
}

type Images = Partial<Record<ThinningMethod, string>>;

/** 細線化の3方式の完成品を用意する。選んでいる方式を切り替えただけでは作り直さない */
export function useThinningCompare({ enabled, word, font, customOffsets, params, isGenerating, mainResult }: Options) {
  const [loaded, setLoaded] = useState<{ key: string; word: string; images: Images } | null>(null);
  const [failedKey, setFailedKey] = useState<string | null>(null);

  const key = useMemo(() => {
    const request: GenerateParams = {
      word,
      font,
      customOffsets: customOffsets || undefined,
      strokeThickness: params.strokeThickness,
      brushStyle: params.brushStyle,
      brushAngle: params.brushAngle,
      strokeTaper: params.strokeTaper,
      strokeModulation: params.strokeModulation,
      enableSnap: params.snapStrength > 0,
      snapStrength: params.snapStrength,
      warpMethod: params.warpMethod,
      diffBlend: params.diffBlend,
      preBold: params.preBold,
    };
    const variants: ThinningVariant[] = THINNING_METHODS.map((method) => ({
      thinningMethod: method,
      speckSize: method === params.thinningMethod
        ? params.speckSize
        : speckSizeAfterSwitch(params.speckSize, params.thinningMethod, method),
      strokeGap: params.strokeGap,
    }));
    return JSON.stringify({ request, variants });
  }, [word, font, customOffsets, params]);

  const isCurrent = loaded?.key === key;
  const failed = failedKey === key;

  useEffect(() => {
    if (!enabled || !word || isGenerating || isCurrent || failed) return;
    const controller = new AbortController();
    // スライダーを動かしている間は待つ
    const timer = setTimeout(async () => {
      const { request, variants } = JSON.parse(key) as { request: GenerateParams; variants: ThinningVariant[] };
      try {
        const res = await compareThinning(request, variants, controller.signal);
        if (controller.signal.aborted) return;
        if (res.cancelled) {
          setFailedKey(key);
          return;
        }
        const images: Images = {};
        for (const item of res.items) images[item.thinning_method] = item.data;
        setLoaded({ key, word, images });
      } catch (err) {
        if (controller.signal.aborted) return;
        console.error("方式の比較エラー:", err);
        setFailedKey(key);
      }
    }, 400);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [enabled, word, key, isGenerating, isCurrent, failed]);

  // 別の単語の絵は見せない。同じ単語の設定変更中は、前の絵を残す
  const images: Images = loaded?.word === word ? { ...loaded.images } : {};
  const mainMethod = mainResult?.details?.thinning_method as ThinningMethod | undefined;
  if (!isCurrent && !isGenerating && mainMethod && mainResult?.details?.word === word) {
    images[mainMethod] = mainResult.data;
  }

  return {
    images,
    isLoading: enabled && !!word && !isCurrent && !failed,
    failed,
    retry: () => setFailedKey(null),
  };
}
