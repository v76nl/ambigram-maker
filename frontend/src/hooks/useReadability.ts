import { useEffect, useMemo, useState } from "react";
import { evaluateReadability } from "../services/api";
import type { GenerateParams, ReadabilityResponse } from "../services/api";
import type { AmbigramParams } from "./useAmbigramParams";

interface Options {
  engine: string;
  word: string;
  font: string;
  customOffsets: [number, number][] | null;
  params: AmbigramParams;
  /** 主の画像を生成中か。終わるまで待つ */
  isGenerating: boolean;
}

/** 表示中の完成品を文字認識モデルに読ませた結果を用意する。骨格平均化と論理積＋膨張だけが対象 */
export function useReadability({ engine, word, font, customOffsets, params, isGenerating }: Options) {
  const [loaded, setLoaded] = useState<{ key: string; word: string; data: ReadabilityResponse } | null>(null);
  const [failedKey, setFailedKey] = useState<string | null>(null);
  const supported = engine === "skeleton" || engine === "morphology";

  const key = useMemo(() => {
    const common = {
      word,
      engine: engine as GenerateParams["engine"],
      font,
      customOffsets: customOffsets || undefined,
      enableSnap: params.snapStrength > 0,
      snapStrength: params.snapStrength,
      warpMethod: params.warpMethod,
      diffBlend: params.diffBlend,
      preBold: params.preBold,
    };
    const request: GenerateParams = engine === "morphology"
      ? { ...common, dilationSize: params.dilationSize, smoothness: params.smoothness }
      : {
          ...common,
          strokeThickness: params.strokeThickness,
          brushStyle: params.brushStyle,
          brushAngle: params.brushAngle,
          strokeTaper: params.strokeTaper,
          strokeModulation: params.strokeModulation,
          speckSize: params.speckSize,
          thinningMethod: params.thinningMethod,
          strokeGap: params.strokeGap,
        };
    return JSON.stringify(request);
  }, [engine, word, font, customOffsets, params]);

  const isCurrent = loaded?.key === key;
  const failed = failedKey === key;

  useEffect(() => {
    if (!supported || !word || isGenerating || isCurrent || failed) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const data = await evaluateReadability(JSON.parse(key), controller.signal);
        if (controller.signal.aborted) return;
        if (data.cancelled) setFailedKey(key);
        else setLoaded({ key, word, data });
      } catch (err) {
        if (controller.signal.aborted) return;
        console.error("文字認識モデルの評価エラー:", err);
        setFailedKey(key);
      }
    }, 600);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [supported, word, key, isGenerating, isCurrent, failed]);

  return {
    // 設定の変更中は前の値を残すが、別の単語の値や、失敗したときの古い値は見せない
    data: supported && loaded?.word === word && !failed ? loaded.data : null,
    isLoading: supported && !!word && !isCurrent && !failed,
    /** 表示中の完成品と対応する値。書き出しにはこちらを使う */
    currentData: supported && isCurrent ? loaded.data : null,
  };
}
