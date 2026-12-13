# 競艇AI予想 v7 — 6艇相互関係・条件付き着順LightGBM

既存の boat-ai GitHub Pages を更新する版です。過去検証は利益や的中を保証しません。20歳未満の舟券購入は禁止です。

## 更新方法（Windows・GitHub Web）

1. ZIPを新規フォルダに展開。main の Upload files で `build.py`, `source.py`, `ml.py`, `v6.py`, **`v7.py`**, `requirements.txt`, `README.md`, `.gitignore` を登録。ZIP自体を登録しないでください。
2. https://github.com/akito1980smile-cmyk/boat-ai/upload/main/site で **site 内のファイル** を上書き。`site/site` にしないこと。特に index.html、app.js、sw.js、manifest.webmanifest が重要です。tests も `/upload/main/tests` で中身を上書き。各操作で Commit changes。
3. https://github.com/akito1980smile-cmyk/boat-ai/edit/main/.github/workflows/pages.yml で ZIP 内の `.github/workflows/pages.yml` の全文に置き換え、Commit changes。途中の旧設定による処理は失敗することがあります。最後のコミットの実行を確認してください。
4. Actions の最後の build/deploy が成功したら https://akito1980smile-cmyk.github.io/boat-ai/index.html?v=7 を開く。Ctrl+F5 またはシークレットウィンドウで BOAT AI / V7 と「学習済み v7 条件付きLightGBM」を確認。
5. 「学習・検証」の v4・v5・v6・v7 同一期間比較および「条件付き着順の精度比較」を確認。公開URL、Pages設定、Safariのホーム画面追加は従来のままです。

## 変更内容

- 1着確率は v6 の固定重みアンサンブル（90/180/365/730日枠、1号艇敗戦専用分類器を含む）を維持。今回の変更は2・3着条件付きモデル。決まり手モデルもv6を維持。
- 2着分類器は実際の1着艇を除く5候補、3着分類器は実際の1・2着艇を除く4候補で学習。先行艇の特徴、候補艇との差、艇番距離、全6艇の艇番順の展示・ST・能力・モーターなどを使用。学習時の実際の先行着順は条件ラベルであり、推論時は全仮定を列挙するため対象レースの実際の結果は不要。
- P(a,b,c)=P(a)P(b|a)P(c|a,b)。各条件内で正規化し、120通りを合計1にする。1着の周辺確率はv6と一致。120クラスを直接学習する方式ではない。
- レース予想画面で仮定の1着・2着を変更して条件付き確率を閲覧できる。締切後は新規予測を非表示。
- 同じ直近30取得日のv4/v5/v6/v7比較。先行着順を実際の結果に固定した条件付き2・3着の精度/対数損失と3連単全体の対数損失も比較。条件付き診断値はレース前の的中率ではない。別の直前30取得日でもv7を独立検証（100日以上取得時）。
- v6の履歴特徴、展示情報マスク比較、1号艇敗戦分析、決まり手、過去再現等は継承。モーター交換は公式日ではなく稼働間隔・公表率リセットからの推定。オッズ未反映。
- 730日は取得上限（検証期間を含む）。過去最終版の展示情報と実際の締切前情報は異なる場合がある。回収率は最上位3連単1点各100円の仮想過去検証。公開処理はv7のHTML/JS/生成データを検証してから実施。前版キャッシュ再利用。20分間隔の更新設定は継承したが計算量が増えるため遅延・タイムアウト・実行時間制限の可能性がある。

## テストとデータ

非公式 Boatrace Open API: https://boatraceopenapi.github.io/ 。公式: https://www.boatrace.jp/ 。Python 3.12推奨。`python -m pip install -r requirements.txt`、`python -m unittest discover -s tests`、`python build.py --days 730`。
単体テスト29項目、人工データ360レースによるデータ生成（2検証期間、再現、開催カード）、JS構文、ZIP整合性を確認。実データ学習精度・GitHub実行時間・Safari実機は未確認。人工データの精度は実データの精度を意味しない。
