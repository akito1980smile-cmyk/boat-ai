# 競艇AI予想 v8 — 展示スタート隊形・1マーク展開推定・決まり手連動

既存の boat-ai GitHub Pages 更新版。レース前の確率は不確実であり、的中や利益を保証しません。20歳未満の舟券購入は禁止です。

## 更新（v7から）

1. ZIPを新しいフォルダに展開。https://github.com/akito1980smile-cmyk/boat-ai/upload/main で `build.py`, `source.py`, `v8.py`, `README.md` を登録。v7の `ml.py`, `v6.py`, `v7.py`, `requirements.txt` は維持（完全版ZIPにも同梱）。
2. https://github.com/akito1980smile-cmyk/boat-ai/upload/main/site で ZIP の site 内の `index.html`, `app.js`, `sw.js`, `manifest.webmanifest` を上書き。`site/site` にしない。既存 data.json とアイコンは維持してよい（データはビルド時に生成）。
3. https://github.com/akito1980smile-cmyk/boat-ai/upload/main/tests で `test_v8.py` を追加。他のテストは維持。
4. https://github.com/akito1980smile-cmyk/boat-ai/edit/main/.github/workflows/pages.yml で `.github/workflows/pages.yml` の全文を上書き。各操作で Commit changes。途中の旧設定での実行は失敗する場合があります。最後のコミットの実行を確認。
5. build/deploy の成功後、https://akito1980smile-cmyk.github.io/boat-ai/index.html?v=8 を開き、Ctrl+F5 またはシークレットウィンドウで BOAT AI / V8 と「学習済み v8 展開連動LightGBM」を確認。既存の公開URL、Pages設定、Safariのホーム画面追加はそのまま。

## モデルの変更

- v7の1着確率（90/180/365/730日アンサンブルおよび1号艇敗戦専用モデル）と条件付き着順モデルを維持。
- 決まり手LightGBMを拡張。仮定した勝者の特徴に加え、全6艇の特徴、展示進入順、展示STの内外差、隣接艇との差、展示Fの別フラグ、展示タイム、風・波高等を使用。展示進入が完全でない場合は艇番順を使用し、欠損を明示する。
- 実際の勝者・決まり手・着順を学習ラベルとして使用。過去の同一勝者、競艇場、展示隊形（内外ST差・進入変化）の条件付き着順頻度から平滑化した尤度比を算出し、v7の着順分布を補正。少数例の過大反応を避ける階層平滑化と比率上限を使用。決まり手ごとの着順分布を混合し、全120通りの確率を再計算。
- P(a,b,c,m)=P(a)P(m|a)P(b,c|a,m)。720通りの同時確率が合計1、1着の周辺確率はv7と一致。決まり手の混合と着順補正は近似モデルであり720クラスの直接分類ではない。
- 画面で展示進入、展示ST差、決まり手の推定確率、仮定した決まり手での全6艇の着順別確率を表示。1マークの実測位置、航跡、速度は取得していないため、決まり手に基づく展開推定のみ。決まり手の抜き・恵まれは1マークだけで決まるものではない。本番STや実際の結果を予測対象レースの入力に使わない。
- v4〜v8を同じ直近30取得日で比較。v7/v8の全体決まり手的中率、決まり手対数損失、勝者条件付き決まり手対数損失、着順・決まり手同時対数損失を追加。v6/v7/v8の条件付き着順の診断値も維持。直前30取得日を別学習で独立検証（100日以上取得時）。
- 過去データの通信エラーは最大3回試行（403/404は再試行しない）、キャッシュは完了済みのデータのみ、書き込みは一時ファイル経由。以前のキャッシュを再利用。欠損日がなくなる保証はない。
- 730日は取得上限（検証期間を含む）。過去最終版の展示情報は実際の締切前の状態と異なる場合がある。回収率は最上位3連単1点各100円の仮想検証。オッズ、実測潮位・潮流は未反映。モーター交換は暫定推定。
- GitHub Actionsでは学習前にv8のソースと画面を確認し、公開前に生成データと比較指標を検証。20分間隔の設定は継承。実行時間増加による遅延・混雑・実行制限の可能性があり、学習と直前取得の分離は未実装。

## テスト・データ

非公式 Boatrace Open API: https://boatraceopenapi.github.io/ 。公式: https://www.boatrace.jp/ 。Python 3.12推奨。
`python -m pip install -r requirements.txt`、`python -m unittest discover -s tests`、`python build.py --days 730`。
単体テスト33項目、人工データ360レースを用いた学習・独立検証・再現・開催カード生成、JS構文を確認。実データの精度、GitHub実行時間、Safari実機は未確認。
