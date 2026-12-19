import React, { useEffect, useState, useCallback, useRef } from "react";
import { CheckCircle2 } from "lucide-react";
import type { WordItem, EngineResult, FontMeta, ReadabilityResponse, WordFontsEval } from "./services/api";
import {
  evaluateWord,
  generateAmbigram,
  getAvailableFonts,
  evaluateOffsets,
  evaluateReadability,
  evaluateWordFonts,
} from "./services/api";
import { useWordSearch } from "./hooks/useWordSearch";
import { useAmbigramParams } from "./hooks/useAmbigramParams";
import { useThinningCompare } from "./hooks/useThinningCompare";
import { parseAmbigramConfig } from "./utils/configParser";
import { WordSearch } from "./components/WordSearch";
import { AmbigramViewer } from "./components/AmbigramViewer";
import { ThinningCompare } from "./components/ThinningCompare";
import { SymmetryCard } from "./components/SymmetryCard";
import { FontSelector } from "./components/FontSelector";
import { EngineCompare } from "./components/EngineCompare";
import { ExportBar } from "./components/ExportBar";
import { PinnedGallery } from "./components/PinnedGallery";
import type { PinnedAmbigram } from "./types/pinned";

const COMPARE_OPEN_KEY = "ambigram.thinningCompareOpen";

export const App: React.FC = () => {
  // 単語探索カスタムフック
  const {
    words,
    totalScannedCount,
    hasMore,
    loadMoreWords,
    selectedWord,
    setSelectedWord,
    searchQuery,
    setSearchQuery,
    minLength,
    maxLength,
    setMinLength,
    setMaxLength,
    commonOnly,
    setCommonOnly,
    includeHiragana,
    includeKanji,
    includeKatakana,
    includePhrase,
    handleToggleHiragana,
    handleToggleKanji,
    handleToggleKatakana,
    handleTogglePhrase,
    minScore,
    setMinScore,
    isLoadingWords,
    loadError,
    loadWords,
    handleCustomWord,
  } = useWordSearch();

  // フォント最適化ステート
  const [selectedFont, setSelectedFont] = useState<string>("auto");
  const [availableFonts, setAvailableFonts] = useState<FontMeta[]>([]);
  // 手動XYシフトオフセット & リアルタイム再計算スコア
  const [customOffsets, setCustomOffsets] = useState<[number, number][] | null>(null);
  const [recalculatedScore, setRecalculatedScore] = useState<number | null>(null);

  // グラフィック生成ステート (デフォルト: 骨格平均化)
  const [activeEngine, setActiveEngine] = useState<string>("skeleton");
  const [results, setResults] = useState<{
    vector?: EngineResult;
    morphology?: EngineResult;
    skeleton?: EngineResult;
    bitmap?: EngineResult;
    gemini?: EngineResult;
  }>({});
  const [isGenerating, setIsGenerating] = useState<boolean>(false);

  // アンビグラム生成パラメータカスタムフック
  const {
    params,
    setBlendRatio,
    setHighlightMode,
    setDilationSize,
    setStrokeThickness,
    setBrushStyle,
    setStrokeModulation,
    setSpeckSize,
    setThinningMethod,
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
  } = useAmbigramParams();

  const [readabilityData, setReadabilityData] = useState<ReadabilityResponse | null>(null);
  const [isReadabilityLoading, setIsReadabilityLoading] = useState<boolean>(false);
  const [importToast, setImportToast] = useState<string | null>(null);

  // フォント一覧の取得
  useEffect(() => {
    getAvailableFonts()
      .then(setAvailableFonts)
      .catch((err) => console.error("フォント一覧取得エラー:", err));
  }, []);

  // 全フォントの順位。フォントを指定した生成の結果には、そのフォントのスコアしか含まれないため別に持つ
  const [fontRanking, setFontRanking] = useState<{ word: string; data: WordFontsEval } | null>(null);

  // メイン画像生成の先行リクエストキャンセル用 & シーケンス番号管理
  const generateAbortRef = useRef<AbortController | null>(null);
  const generationSeqRef = useRef<number>(0);
  const prevWordRef = useRef<string | null>(null);
  const lastGeneratedKeyRef = useRef<string>("");
  const lastReadabilityKeyRef = useRef<string>("");

  const getGenerationKey = useCallback(
    (
      wordText: string,
      engine: string,
      font: string,
      offsets: [number, number][] | null,
      p: typeof params,
      highlight?: boolean
    ) => {
      return JSON.stringify({
        w: wordText,
        e: engine,
        f: font,
        o: offsets,
        h: highlight !== undefined ? highlight : p.highlightMode,
        p: {
          blendRatio: p.blendRatio,
          dilationSize: p.dilationSize,
          strokeThickness: p.strokeThickness,
          brushStyle: p.brushStyle,
          strokeModulation: p.strokeModulation,
          speckSize: p.speckSize,
          thinningMethod: p.thinningMethod,
          strokeGap: p.strokeGap,
          diffBlend: p.diffBlend,
          preBold: p.preBold,
          snapStrength: p.snapStrength,
          warpMethod: p.warpMethod,
          blendWeight: p.blendWeight,
          smoothness: p.smoothness,
          thresholdVal: p.thresholdVal,
          stylePrompt: p.stylePrompt,
        },
      });
    },
    []
  );

  // アンビグラム生成
  const triggerGenerate = useCallback(
    async (
      wordToGen: WordItem | null,
      engineToGen?: string,
      overrideHighlight?: boolean,
      fontToGen?: string,
      offsetsToGen?: [number, number][] | null
    ) => {
      if (!wordToGen) return;

      // 直前の未完了な画像生成リクエストを即座にキャンセル
      if (generateAbortRef.current) {
        generateAbortRef.current.abort();
      }
      const controller = new AbortController();
      generateAbortRef.current = controller;

      const seq = ++generationSeqRef.current;
      setIsGenerating(true);

      try {
        const targetText = wordToGen.target_text || wordToGen.primary_display || wordToGen.word || wordToGen.reading;
        const offsets = offsetsToGen !== undefined ? offsetsToGen : customOffsets;
        const response = await generateAmbigram(
          {
            word: targetText,
            engine: (engineToGen || activeEngine) as any,
            font: fontToGen || selectedFont,
            customOffsets: offsets || undefined,
            blendRatio: params.blendRatio,
            strokeWidth: 0.0,
            highlightMode: overrideHighlight !== undefined ? overrideHighlight : params.highlightMode,
            dilationSize: params.dilationSize,
            strokeThickness: params.strokeThickness,
            brushStyle: params.brushStyle,
            strokeModulation: params.strokeModulation,
            speckSize: params.speckSize,
            thinningMethod: params.thinningMethod,
            strokeGap: params.strokeGap,
            enableSnap: params.snapStrength > 0,
            snapStrength: params.snapStrength,
            warpMethod: params.warpMethod,
            diffBlend: params.diffBlend,
            preBold: params.preBold,
            blendWeight: params.blendWeight,
            smoothness: params.smoothness,
            thresholdVal: params.thresholdVal,
            apiKey: params.apiKey || undefined,
            stylePrompt: params.stylePrompt,
          },
          controller.signal
        );

        // 最新のリクエストの場合のみ結果を反映 (古い破棄済みレスポンスを無視)
        if (seq === generationSeqRef.current && !response.cancelled) {
          setResults((prev) => ({
            ...prev,
            ...response.results,
          }));
        }
      } catch (err: any) {
        if (err.name !== "AbortError") {
          console.error("生成エラー:", err);
        }
      } finally {
        if (seq === generationSeqRef.current) {
          setIsGenerating(false);
          generateAbortRef.current = null;
        }
      }
    },
    [activeEngine, selectedFont, customOffsets, params]
  );

  // 可読性評価の先行リクエストキャンセル用
  const readabilityAbortRef = useRef<AbortController | null>(null);

  // 客観的文字認識・可読性評価の更新 (バックグラウンド低優先度実行)
  const updateReadability = useCallback(
    async (wordToEval: WordItem | null, fontId?: string, offsets?: [number, number][]) => {
      if (!wordToEval) return;
      const targetText = wordToEval.target_text || wordToEval.primary_display || wordToEval.word || wordToEval.reading;

      // 直前の未完了リクエストを即座にキャンセルしてバックエンドのCPU負荷を解放
      if (readabilityAbortRef.current) {
        readabilityAbortRef.current.abort();
      }
      const controller = new AbortController();
      readabilityAbortRef.current = controller;

      setIsReadabilityLoading(true);
      try {
        const res = await evaluateReadability(
          targetText,
          fontId || selectedFont,
          offsets || customOffsets || undefined,
          controller.signal
        );
        setReadabilityData(res);
      } catch (err: any) {
        if (err.name !== "AbortError") {
          console.error("可読性評価取得エラー:", err);
        }
      } finally {
        if (readabilityAbortRef.current === controller) {
          setIsReadabilityLoading(false);
          readabilityAbortRef.current = null;
        }
      }
    },
    [selectedFont, customOffsets]
  );

  // 全フォントの順位の取得 (画像の生成を優先し、最初の結果が出てから単語ごとに1回だけ)
  const currentWordKey = selectedWord
    ? selectedWord.target_text || selectedWord.primary_display || selectedWord.word || selectedWord.reading
    : "";
  const hasResult = Object.keys(results).length > 0;
  const hasRanking = fontRanking?.word === currentWordKey;
  useEffect(() => {
    if (!currentWordKey || !hasResult || hasRanking) return;
    let cancelled = false;
    evaluateWordFonts(currentWordKey)
      .then((data) => {
        if (!cancelled) setFontRanking({ word: currentWordKey, data });
      })
      .catch((err) => console.error("フォント順位の取得エラー:", err));
    return () => {
      cancelled = true;
    };
  }, [currentWordKey, hasResult, hasRanking]);

  // 手動XYシフト変更ハンドラ（即座に一致率を再計算）
  const handleCustomOffsetsChange = useCallback(
    (newOffsets: [number, number][]) => {
      setCustomOffsets(newOffsets);
      const targetText =
        selectedWord?.target_text ||
        selectedWord?.primary_display ||
        selectedWord?.word ||
        selectedWord?.reading;
      if (targetText) {
        evaluateOffsets(targetText, selectedFont, newOffsets)
          .then((res) => {
            setRecalculatedScore(res.score);
          })
          .catch((err) => console.error("オフセット評価エラー:", err));
      }
    },
    [selectedWord, selectedFont]
  );

  // 手動XYシフトのリセット
  const handleResetOffsets = useCallback(() => {
    setCustomOffsets(null);
    setRecalculatedScore(null);
    if (selectedWord) {
      triggerGenerate(selectedWord, undefined, undefined, undefined, null);
    }
  }, [selectedWord, triggerGenerate]);

  // フォント変更ハンドラ (手動シフトをリセット)
  const handleFontChange = useCallback((fontId: string) => {
    setSelectedFont(fontId);
    setCustomOffsets(null);
    setRecalculatedScore(null);
  }, []);

  // 1. メイン画像生成の統合エフェクト (単語変更時は0ms即時、スライダー等変更時は150msデバウンス)
  useEffect(() => {
    if (!selectedWord) return;
    const currentWordText =
      selectedWord.target_text || selectedWord.primary_display || selectedWord.word || selectedWord.reading;

    const currentKey = getGenerationKey(
      currentWordText,
      activeEngine,
      selectedFont,
      customOffsets,
      params
    );

    // 既に同一条件で生成済みまたはリクエスト中の場合はスキップ（点滅・無限ループ防止）
    if (currentKey === lastGeneratedKeyRef.current) {
      return;
    }

    const isWordChanged = prevWordRef.current !== currentWordText;
    prevWordRef.current = currentWordText;

    // 単語変更時は待機ゼロ (0ms) で最優先即時発火、スライダー等パラメータ変更時は 150ms デバウンス
    const delay = isWordChanged ? 0 : 150;

    const timer = setTimeout(() => {
      lastGeneratedKeyRef.current = currentKey;
      triggerGenerate(selectedWord);
    }, delay);

    return () => clearTimeout(timer);
  }, [
    selectedWord,
    activeEngine,
    selectedFont,
    customOffsets,
    params,
    triggerGenerate,
    getGenerationKey,
  ]);

  // 2. 客観文字認識・可読性評価 (バックグラウンド低優先度実行: 600ms デバウンス & スライダー操作影響ゼロ)
  useEffect(() => {
    if (!selectedWord) return;
    const currentWordText =
      selectedWord.target_text || selectedWord.primary_display || selectedWord.word || selectedWord.reading;
    const key = `${currentWordText}|${selectedFont}|${JSON.stringify(customOffsets)}`;
    if (key === lastReadabilityKeyRef.current) return;

    const timer = setTimeout(() => {
      lastReadabilityKeyRef.current = key;
      updateReadability(selectedWord, selectedFont, customOffsets || undefined);
    }, 600);

    return () => clearTimeout(timer);
  }, [
    selectedWord,
    selectedFont,
    customOffsets,
    updateReadability,
  ]);

  // 3. 細線化の3方式の比較 (開いている間だけ、主の画像の生成後に作る)
  const [isCompareOpen, setIsCompareOpen] = useState<boolean>(() => localStorage.getItem(COMPARE_OPEN_KEY) === "1");
  const toggleCompare = () => {
    localStorage.setItem(COMPARE_OPEN_KEY, isCompareOpen ? "0" : "1");
    setIsCompareOpen(!isCompareOpen);
  };
  const thinningCompare = useThinningCompare({
    enabled: isCompareOpen && activeEngine === "skeleton",
    word: currentWordKey,
    font: selectedFont,
    customOffsets,
    params,
    isGenerating,
    mainResult: results.skeleton ?? null,
  });

  const handleToggleHighlightMode = () => {
    const nextVal = !params.highlightMode;
    setHighlightMode(nextVal);
    if (selectedWord && activeEngine === "vector") {
      lastGeneratedKeyRef.current = ""; // 強制再生成
      triggerGenerate(selectedWord, "vector", nextVal);
    }
  };

  // 単語選択ハンドラ (現在処理中の全処理を取り消して最優先割り込み)
  const handleSelectWord = (w: WordItem) => {
    // 選択中の単語をもう一度押しても条件は変わらず、生成が始まらない。結果を消すと「生成中」のまま止まる
    if (w === selectedWord && !customOffsets) return;

    // 1. ブラウザ側で先行リクエスト (画像生成・可読性評価) を即座に強制中断
    if (generateAbortRef.current) {
      generateAbortRef.current.abort();
      generateAbortRef.current = null;
    }
    if (readabilityAbortRef.current) {
      readabilityAbortRef.current.abort();
      readabilityAbortRef.current = null;
    }

    // 2. 直前の画像結果をクリアし、即座に生成中インジケータへ切り替え (視覚的即時フィードバック)
    setResults({});
    setIsGenerating(true);

    // 3. 状態の更新 (useEffect の delay: 0ms 最優先発火に委ねることで二重発火を完全排除)
    setSelectedWord(w);
    setCustomOffsets(null);
    setRecalculatedScore(null);
    lastGeneratedKeyRef.current = "";
    lastReadabilityKeyRef.current = "";
  };

  // 自由入力単語の送信ハンドラ
  const handleCustomWordSubmit = async (inputWord: string) => {
    if (generateAbortRef.current) {
      generateAbortRef.current.abort();
      generateAbortRef.current = null;
    }
    if (readabilityAbortRef.current) {
      readabilityAbortRef.current.abort();
      readabilityAbortRef.current = null;
    }
    setResults({});
    setIsGenerating(true);
    setCustomOffsets(null);
    setRecalculatedScore(null);
    lastGeneratedKeyRef.current = "";
    lastReadabilityKeyRef.current = "";
    const evaluated = await handleCustomWord(inputWord);
    if (!evaluated) setIsGenerating(false);
  };

  // 設定インポート (parameters.json) ハンドラ
  const handleImportConfig = useCallback(
    async (importedData: any) => {
      try {
        const config = parseAmbigramConfig(importedData);

        // 各種生成パラメータの一括適用 (カスタムフックへ委譲)
        applyImportedConfig(config);

        setActiveEngine(config.engine);
        setSelectedFont(config.font);
        setCustomOffsets(config.offsets);
        setRecalculatedScore(null);

        // 単語アイテムの解決
        let targetWordItem = words.find(
          (w) => (w.target_text || w.primary_display || w.word || w.reading) === config.word
        );
        if (!targetWordItem) {
          targetWordItem = await evaluateWord(config.word);
        }
        setSelectedWord(targetWordItem);

        // 成功フィードバック
        setImportToast(`設定を復元しました: 「${config.word}」(${config.engine})`);
        setTimeout(() => setImportToast(null), 4000);
      } catch (err: any) {
        console.error("設定インポートエラー:", err);
        alert(`設定ファイルのインポートに失敗しました: ${err.message || err}`);
      }
    },
    [words, setSelectedWord, applyImportedConfig]
  );

  const currentResult = results[activeEngine as keyof typeof results] || null;

  // 固定（ピン留め）アンビグラム一覧 (localStorage永続化)
  const [pinnedList, setPinnedList] = useState<PinnedAmbigram[]>(() => {
    try {
      const saved = localStorage.getItem("ambigram_pinned_results");
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem("ambigram_pinned_results", JSON.stringify(pinnedList));
    } catch (e) {
      console.warn("ピン留め結果の保存に失敗しました:", e);
    }
  }, [pinnedList]);

  const currentWordText =
    selectedWord?.target_text ||
    selectedWord?.primary_display ||
    selectedWord?.word ||
    selectedWord?.reading ||
    "";

  // 現在の結果が固定されているか判定
  const isCurrentResultPinned = pinnedList.some(
    (p) =>
      p.word === currentWordText &&
      p.fontId === selectedFont &&
      p.engine === activeEngine
  );

  const handleTogglePinResult = useCallback(() => {
    if (!selectedWord || !currentResult || currentResult.type === "error") return;

    if (isCurrentResultPinned) {
      // ピン解除
      setPinnedList((prev) =>
        prev.filter(
          (p) =>
            !(
              p.word === currentWordText &&
              p.fontId === selectedFont &&
              p.engine === activeEngine
            )
        )
      );
      setImportToast(`固定を解除しました: 「${currentWordText}」`);
      setTimeout(() => setImportToast(null), 3000);
    } else {
      // ピン留め追加
      const fontMeta = availableFonts.find((f) => f.id === selectedFont);
      const fontName = fontMeta?.name || selectedFont;
      const newItem: PinnedAmbigram = {
        id: `pin-${Date.now()}-${Math.random().toString(36).substring(2, 7)}`,
        word: currentWordText,
        wordItem: selectedWord,
        fontId: selectedFont,
        fontName,
        engine: activeEngine,
        result: currentResult,
        score: recalculatedScore ?? selectedWord.score,
        createdAt: Date.now(),
      };
      setPinnedList((prev) => [newItem, ...prev]);
      setImportToast(`結果を固定しました: 「${currentWordText}」(${fontName})`);
      setTimeout(() => setImportToast(null), 3000);
    }
  }, [
    selectedWord,
    currentResult,
    isCurrentResultPinned,
    currentWordText,
    selectedFont,
    activeEngine,
    availableFonts,
    recalculatedScore,
  ]);

  const handleRemovePinned = useCallback((id: string) => {
    setPinnedList((prev) => prev.filter((p) => p.id !== id));
  }, []);

  const handleClearAllPinned = useCallback(() => {
    if (window.confirm("固定した比較結果をすべて解除しますか？")) {
      setPinnedList([]);
    }
  }, []);

  const handleApplyPinned = useCallback(
    (item: PinnedAmbigram) => {
      setSelectedWord(item.wordItem);
      setSelectedFont(item.fontId);
      setActiveEngine(item.engine);
      setResults((prev) => ({
        ...prev,
        [item.engine]: item.result,
      }));
      setImportToast(`固定結果を適用しました: 「${item.word}」(${item.fontName})`);
      setTimeout(() => setImportToast(null), 3000);
    },
    [setSelectedWord]
  );

  return (
    <div className="app-container">
      {/* Main Layout (3ペイン) */}
      <main className="main-content-3pane">
        {/* 左ペイン: 単語探索 & フィルタ */}
        <aside className="pane-left">
          <WordSearch
            words={words}
            totalScannedCount={totalScannedCount}
            hasMore={hasMore}
            onLoadMore={loadMoreWords}
            selectedWord={selectedWord}
            onSelectWord={handleSelectWord}
            onCustomWordSubmit={handleCustomWordSubmit}
            searchQuery={searchQuery}
            onSearchQueryChange={setSearchQuery}
            minLength={minLength}
            maxLength={maxLength}
            onLengthChange={(min, max) => {
              setMinLength(min);
              setMaxLength(max);
            }}
            commonOnly={commonOnly}
            onCommonOnlyChange={(val) => setCommonOnly(val)}
            includeHiragana={includeHiragana}
            includeKanji={includeKanji}
            includeKatakana={includeKatakana}
            includePhrase={includePhrase}
            onToggleHiragana={handleToggleHiragana}
            onToggleKanji={handleToggleKanji}
            onToggleKatakana={handleToggleKatakana}
            onTogglePhrase={handleTogglePhrase}
            minScore={minScore}
            onMinScoreChange={setMinScore}
            isLoading={isLoadingWords}
            loadError={loadError}
            onRetry={loadWords}
          />
        </aside>

        {/* 中央ペイン: ビューワー・反転・比較 & 固定ギャラリー */}
        <section className="pane-center">
          <AmbigramViewer
            wordItem={selectedWord}
            activeResult={currentResult}
            activeEngine={activeEngine}
            onEngineChange={(engine) => setActiveEngine(engine)}
            highlightMode={params.highlightMode}
            onToggleHighlightMode={handleToggleHighlightMode}
            readabilityData={readabilityData}
            isReadabilityLoading={isReadabilityLoading}
            isGenerating={isGenerating}
            onPinResult={handleTogglePinResult}
            isCurrentResultPinned={isCurrentResultPinned}
            belowCanvas={
              activeEngine === "skeleton" && (
                <ThinningCompare
                  isOpen={isCompareOpen}
                  onToggle={toggleCompare}
                  images={thinningCompare.images}
                  selected={params.thinningMethod}
                  onSelect={setThinningMethod}
                  isLoading={thinningCompare.isLoading}
                  failed={thinningCompare.failed}
                  onRetry={thinningCompare.retry}
                />
              )
            }
          />

          {/* 複数フォント・単語の比較用 固定結果トレイ */}
          <PinnedGallery
            pinnedList={pinnedList}
            onRemovePinned={handleRemovePinned}
            onClearAll={handleClearAllPinned}
            onApplyPinned={handleApplyPinned}
          />
        </section>

        {/* 右ペイン: 評価詳細・フォント・エンジン比較・微調整 */}
        <aside className="pane-right">
          {/* 先行研究スコア詳細 */}
          <SymmetryCard wordItem={selectedWord} />

          {/* フォント最適化 & 重心位置手動オフセット */}
          <FontSelector
            selectedFont={selectedFont}
            onFontChange={handleFontChange}
            availableFonts={availableFonts}
            activeResult={currentResult}
            fontRanking={hasRanking ? fontRanking?.data : null}
            customOffsets={customOffsets}
            onCustomOffsetsChange={handleCustomOffsetsChange}
            onResetOffsets={handleResetOffsets}
            targetWord={
              selectedWord?.target_text ||
              selectedWord?.primary_display ||
              selectedWord?.word ||
              selectedWord?.reading
            }
            recalculatedScore={recalculatedScore}
          />

          {/* 生成手法比較・パラメータ調整 */}
          <EngineCompare
            activeEngine={activeEngine}
            onEngineChange={(engine) => setActiveEngine(engine)}
            results={results}
            selectedFont={selectedFont}
            onFontChange={setSelectedFont}
            availableFonts={availableFonts}
            blendRatio={params.blendRatio}
            onBlendRatioChange={setBlendRatio}
            dilationSize={params.dilationSize}
            onDilationSizeChange={setDilationSize}
            strokeThickness={params.strokeThickness}
            onStrokeThicknessChange={setStrokeThickness}
            diffBlend={params.diffBlend}
            onDiffBlendChange={setDiffBlend}
            preBold={params.preBold}
            onPreBoldChange={setPreBold}
            brushStyle={params.brushStyle}
            onBrushStyleChange={setBrushStyle}
            strokeModulation={params.strokeModulation}
            speckSize={params.speckSize}
            thinningMethod={params.thinningMethod}
            strokeGap={params.strokeGap}
            onStrokeModulationChange={setStrokeModulation}
            onSpeckSizeChange={setSpeckSize}
            onThinningMethodChange={setThinningMethod}
            onStrokeGapChange={setStrokeGap}
            snapStrength={params.snapStrength}
            onSnapStrengthChange={setSnapStrength}
            warpMethod={params.warpMethod}
            onWarpMethodChange={setWarpMethod}
            blendWeight={params.blendWeight}
            onBlendWeightChange={setBlendWeight}
            smoothness={params.smoothness}
            onSmoothnessChange={setSmoothness}
            thresholdVal={params.thresholdVal}
            onThresholdValChange={setThresholdVal}
            apiKey={params.apiKey}
            onApiKeyChange={setApiKey}
            stylePrompt={params.stylePrompt}
            onStylePromptChange={setStylePrompt}
            onRegenerate={() => triggerGenerate(selectedWord)}
            isGenerating={isGenerating}
          />

          {/* エクスポートバー & 設定インポート */}
          <ExportBar
            wordItem={selectedWord}
            activeResult={currentResult}
            activeEngine={activeEngine}
            selectedFont={selectedFont}
            customOffsets={customOffsets}
            readabilityData={readabilityData}
            dilationSize={params.dilationSize}
            strokeThickness={params.strokeThickness}
            diffBlend={params.diffBlend}
            preBold={params.preBold}
            brushStyle={params.brushStyle}
            strokeModulation={params.strokeModulation}
            speckSize={params.speckSize}
            thinningMethod={params.thinningMethod}
            strokeGap={params.strokeGap}
            enableSnap={params.snapStrength > 0}
            snapStrength={params.snapStrength}
            warpMethod={params.warpMethod}
            blendRatio={params.blendRatio}
            blendWeight={params.blendWeight}
            smoothness={params.smoothness}
            thresholdVal={params.thresholdVal}
            stylePrompt={params.stylePrompt}
            onImportConfig={handleImportConfig}
          />
        </aside>
      </main>

      {/* インポート完了通知トースト */}
      {importToast && (
        <div className="import-toast-banner">
          <CheckCircle2 size={16} color="var(--accent)" />
          <span>{importToast}</span>
        </div>
      )}
    </div>
  );
};

export default App;
