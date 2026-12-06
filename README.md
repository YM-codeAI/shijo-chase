# ジオチェイサー ～烏丸四条編～

京都・四条烏丸の実在の街を舞台に、鬼から逃げながら目的地を目指すブラウザゲームです。
街並みは、国土交通省「プロジェクトPLATEAU」の3D都市モデル（京都市）をもとに再現しています。
three.js 製で、インストール不要、ブラウザですぐに遊べます。

## 遊ぶ

https://shijo-chase.pages.dev/

## 構成

- `game/` — ゲーム本体。`index.html` と `world_v5.js`、PLATEAU から加工した建物データ（`game/plateau/`）など。
- `sim/` — OpenStreetMap データから道路グラフを作り、コース生成や模擬プレイによる検証を行うデータパイプライン（Python）。
- `osm/` — 四条烏丸エリアの OpenStreetMap データ。
- `results/` — 模擬プレイなどの検証結果。

## 製作者

LucaA

## データの出典

- 道路・店名：© OpenStreetMap contributors（ODbL）
- 建物：「3D都市モデル（Project PLATEAU）京都市（2025年度）」（国土交通省）を加工して作成
- 航空写真：地理院タイル（国土地理院）を加工して作成

ゲーム内のタイトル画面にも出典表示があります。

## ライセンス

ソースコードは MIT License です（`LICENSE` を参照）。
ただし、`game/plateau/` や `osm/` などのデータファイルについては、それぞれのデータのライセンス（OpenStreetMap は ODbL、PLATEAU はプロジェクトPLATEAUの利用条件）が適用されます。
