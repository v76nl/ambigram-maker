import React from "react";
import type { ReadabilityResponse } from "../services/api";

interface ReadabilityCardProps {
  data: ReadabilityResponse | null;
  isLoading?: boolean;
}

const formatResult = (prob: number | null, rank: number | null | undefined) =>
  prob === null || !rank ? "未収録" : `${rank}位 (${(prob * 100).toFixed(1)}%)`;

/** 文字認識モデルの結果。モデルはアンビグラムの字形を想定していないため、良し悪しの色分けはせず参考値として見せる */
export const ReadabilityCard: React.FC<ReadabilityCardProps> = ({ data, isLoading = false }) => {
  if (!data && !isLoading) return null;

  return (
    <section className="readability-card" aria-busy={isLoading}>
      <h3 className="readability-title">文字認識モデルの読み取り（参考値）</h3>
      {data ? (
        <div className={`readability-slots ${isLoading ? "loading" : ""}`}>
          {data.slots.map((slot) => (
            <dl key={slot.slot_index} className="readability-slot">
              {([
                ["正", slot.char1, slot.prob1, slot.rank1, slot.top1_pred],
                ["反", slot.char2, slot.prob2, slot.rank2, slot.top2_pred],
              ] as const).map(([side, char, prob, rank, top]) => (
                <div key={side}>
                  <dt>{side}: {char}</dt>
                  <dd>
                    {formatResult(prob, rank)}
                    {top && top !== char && <span className="readability-top">1位は「{top}」</span>}
                  </dd>
                </div>
              ))}
            </dl>
          ))}
        </div>
      ) : (
        <p className="readability-note">読み取り中…</p>
      )}
      <p className="readability-note">
        普通の文字で学習したモデルが、約3,000字の中から選んだ順位と確率です。人の読みやすさとは一致しないことがあります。
      </p>
    </section>
  );
};
