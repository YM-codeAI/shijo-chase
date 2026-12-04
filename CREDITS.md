# 素材の出典

## 架空の街の試作（v6.14、`?map=fict`、`game/fict.js`）
- 外部の素材（画像・テクスチャ・音・3Dモデル・フォント以外のデータ）は使っていない。
  - 外壁・瓦・路面・水たまり・歩道・看板・自販機・信号などの絵は、すべて `game/fict.js` の中で canvas に描いて作っている。
  - 足音・環境音（街のざわめき・車の通過・歩行者信号の誘導音）は、Web Audio でその場で生成している。
- 看板・店名・ロゴ・通り名・会社名（「ヨミセマート」「パークあかり」「月見湯」「白鷺通」など）はすべて架空。
- 文字のフォントは、ゲーム本体と同じ Google Fonts（M PLUS 1p。SIL Open Font License 1.1）を実行時に読み込んで使っている。
- CC0 の素材（Poly Haven・ambientCG など）を使ったら、ここに名前・URL・ライセンスを書き足す。

## Blender で作った架空の街の試作（v6.16、`?map=fict3d`、`game/fict3d/`・`blender/`）
- 素材はすべて Poly Haven（https://polyhaven.com/ ）の CC0（パブリックドメイン。登録不要・無料。https://polyhaven.com/license ）。`blender/fetch_assets.py` で取得（2K の JPG と 4K の HDRI。Git には入れない）。
  ゲームでは、色と明るさをそろえて 4×4 に並べた絵（`game/fict3d/atlas_*.jpg`）と、空の絵（`sky_*.jpg`）に加工して使っている。
  - Asphalt 02（https://polyhaven.com/a/asphalt_02、作者 Rob Tuytel）：車道
  - Road Damaged Clean（https://polyhaven.com/a/road_damaged_clean、作者 Dimitrios Savva）：補修跡・駐車場
  - Interlocking Concrete Pavers（https://polyhaven.com/a/interlocking_concrete_pavers、作者 Amal Kumar）：歩道
  - Concrete Floor 02（https://polyhaven.com/a/concrete_floor_02、作者 Rob Tuytel）：縁石・側溝・路地・地面・屋上
  - Rectangular Facade Tiles（https://polyhaven.com/a/rectangular_facade_tiles、作者 Charlotte Baglioni）：ビルの外壁タイル
  - Rectangular Facade Tiles 02（https://polyhaven.com/a/rectangular_facade_tiles_02、作者 Charlotte Baglioni）：マンションの外壁タイル
  - Concrete Wall 008（https://polyhaven.com/a/concrete_wall_008、作者 Dario Barresi・Charlotte Baglioni）：コンクリートの外壁
  - White Plaster Rough 02（https://polyhaven.com/a/white_plaster_rough_02、作者 Rob Tuytel）：モルタル・漆喰・白線・葉
  - Beige Wall 001（https://polyhaven.com/a/beige_wall_001、作者 Dimitrios Savva・Rico Cilliers）：塗り壁
  - Corrugated Iron 02（https://polyhaven.com/a/corrugated_iron_02、作者 Jenelle van Heerden・Sergej Majboroda）：トタン
  - Painted Metal Shutter（https://polyhaven.com/a/painted_metal_shutter、作者 Dario Barresi・Rico Cilliers・Charlotte Baglioni）：シャッター
  - Weathered Planks（https://polyhaven.com/a/weathered_planks、作者 Dario Barresi・Dimitrios Savva）：町家の木部
  - Japanese Cedar Planks（https://polyhaven.com/a/japanese_cedar_planks、作者 Charlotte Baglioni・Rico Cilliers）：犬矢来
  - Square Tiled Wall（https://polyhaven.com/a/square_tiled_wall、作者 Charlotte Baglioni）：小さなタイル（銭湯・水槽）
  - Metal Plate（https://polyhaven.com/a/metal_plate、作者 Rob Tuytel）：金属の小物・サッシ
  - Grey Roof Tiles 02（https://polyhaven.com/a/grey_roof_tiles_02、作者 Rob Tuytel）：瓦・屋根
  - Kloofendal Overcast (Pure Sky)（https://polyhaven.com/a/kloofendal_overcast_puresky、作者 Greg Zaal）：曇り空（光・背景・映り込み）
- 看板の文字のフォント：BIZ UDゴシック（Morisawa、SIL Open Font License 1.1。Windows に入っているものを Blender で使い、看板の絵 `signs_*.jpg` に描いた）。CC0 ではないので注意（文字を描くために使った唯一の例外）。
- 建物・小物・看板の形と、店名・ロゴ・通り名（「ヨミセマート」「月見湯」「パークあかり」など）はすべてスクリプトで作った架空のもの。
- 読み込み部品：three.js r128 の GLTFLoader・DRACOLoader と Draco のデコーダー（MIT／Apache-2.0）を jsDelivr から実行時に読む。

## 四条烏丸版
- 出典はタイトル画面に表示している（OpenStreetMap・PLATEAU・地理院タイル）。詳しくは CLAUDE.md の「確定した方針」。
