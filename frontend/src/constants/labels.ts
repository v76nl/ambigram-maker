/**
 * 生成パラメータの呼称・ガイドヒントの一元管理定数
 * 呼称や説明を変更する際はこのファイルを1箇所修正するだけで反映されます。
 */
export const PARAM_LABELS = {
  // 手法A (モルフォロジー)
  dilationSize: {
    title: "ストローク太さ (Dilation)",
    hint: { decrease: "線が潰れて黒く詰まるとき", increase: "線が細く読みにくいとき" },
  },
  smoothness: {
    title: "輪郭の滑らかさ (Smoothing)",
    hint: { decrease: "漢字の角や払いを残したいとき", increase: "ジャギーや微小ノイズを消したいとき" },
  },

  // 手法B (スケルトン)
  strokeThickness: {
    title: "骨格線幅 (Stroke Width)",
    hint: { decrease: "線が潰れて黒く詰まるとき", increase: "線が細く読みにくいとき" },
  },
  brushStyle: {
    title: "ブラシ描画スタイル (井上・高橋 §5)",
    calligraphic: "毛筆・楕円筆",
    uniform: "均一丸ペン",
  },
  brushAngle: {
    title: "筆の傾き",
    135: "右下がり",
    45: "従来 (右上がり)",
    hint: {
      135: "毛筆の起筆と同じ向きです。左払いなど、右上がりの線が太くなります",
      45: "右下がりの線が太くなります。以前の作品と同じ結果になります",
    },
  },
  strokeTaper: {
    title: "画の両端を細く",
    hint: { decrease: "画が痩せて見えるとき", increase: "筆の入りと抜きを出したいとき", note: "0%で細くしない" },
    fragmentedHint: "「従来」の細線化では線が細切れになり、数珠のように見えます。「画を離す」か Zhang-Suen と組み合わせるのがおすすめです",
  },
  strokeModulation: {
    title: "筆致の強弱",
  },
  thinningMethod: {
    title: "細線化の方式",
    zhang_suen: "Zhang-Suen",
    morphological: "従来",
    separated: "画を離す",
    zhang_suenHint: "線のつながりを保って細くします。線の先の枝分かれは減りますが、画どうしがつながって見えることがあります",
    separatedHint: "Zhang-Suen のなめらかな線のまま、交わる所で弱いほうの線の端を離します",
    morphologicalHint: "交差部に切れ目が入り、かすれた筆のようになります。以前の作品と同じ結果になります",
  },
  thinningCompare: {
    title: "細線化の方式を並べて比べる",
  },
  strokeGap: {
    title: "画を離す量",
    hint: { decrease: "線が減りすぎて元の字から離れるとき", increase: "画どうしがつながって見えるとき" },
  },
  speckSize: {
    title: "細かな点の除去",
    hint: { decrease: "必要な点や短い線まで消えるとき", increase: "散らばった点を消したいとき", note: "0で除去なし" },
  },

  // 手法A / B 共通ストローク補正
  preBold: {
    title: "事前太らせ (Pre-Bold)",
    hint: { decrease: "太字で骨格同士が近接しすぎるとき", increase: "細字フォントで線が消えるのを防ぐ" },
  },
  diffBlend: {
    title: "異文字パーツ保持 (Diff Blend)",
    hint: { decrease: "共通骨格に寄せて対称性を高めたいとき", increase: "各文字の個別形状を尊重したいとき" },
  },
  enableSnap: {
    title: "近接吸引スナップ",
    hint: "近接ストローク同士を中間の回転対称軸へ滑らかに吸着・一本化",
  },
  snapStrength: {
    title: "近接吸引の強さ",
    hint: { decrease: "原型の文字形状を維持", increase: "相手ストロークへ強く引き寄せて一体化", note: "0%で無変形" },
  },
  warpMethod: {
    title: "変形方式",
    tps: "TPS",
    gaussian: "従来",
    tpsHint: "薄板スプラインで、曲げエネルギーが最小になるように変形します",
    gaussianHint: "移動量をガウシアン平滑化で周囲へ広げます。以前の作品と同じ結果になります",
  },

  // ベクター合成
  blendRatio: {
    title: "合成比率 (Blend Ratio)",
    hint: { decrease: "正位置文字を強く", increase: "180°反転文字を強く" },
  },

  // ビットマップ
  blendWeight: {
    title: "合成重み (Weight)",
    hint: { decrease: "正位置文字を強く", increase: "180°反転文字を強く" },
  },
  bitmapSmoothness: {
    title: "平滑化 (Smoothness)",
    hint: { decrease: "輪郭をシャープに保ちたいとき", increase: "エッジを丸く滑らかにしたいとき" },
  },
  thresholdVal: {
    title: "二値化閾値 (Threshold)",
    hint: { decrease: "かすれた線を拾って太くするとき", increase: "線を細く絞り込むとき" },
  },
} as const;
