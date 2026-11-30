"""看板に出す名前を、日本語の表記に整える（fit_roads.py・export_real.py で共通）"""
import re
JP = re.compile(r"[぀-ヿ㐀-鿿ｦ-ﾟ々〆ヵヶ]")
def name_ja(t, maxlen=14):
    """OSM のタグから看板に出す名前。出さないものは None
    - name:ja に日本語があればそれ。name に日本語があれば、後ろのローマ字の括弧書き「(First Cabin …)」を外して使う
    - ローマ字だけの名前：読み（name:ja-Kana／Hira）があればそれ。無ければ、ブランド（brand タグ）の店だけ残す
      （チェーン店はローマ字の看板を出していることが多い。個人の店は実際の看板の表記を確かめられないので出さない）
    - 長すぎる名前は途中で切らず、日本語の名前なら空白の前（支店名の前）までにする。それでも長ければ出さない"""
    nm = (t.get("name") or "").strip()
    ja = (t.get("name:ja") or "").strip()
    latin = False
    if ja and JP.search(ja): s = ja
    elif JP.search(nm): s = nm
    else:
        kana = t.get("name:ja-Kana") or t.get("name:ja_kana") or t.get("name:ja-Hira")
        if kana and JP.search(kana): s = kana
        elif (t.get("brand") or t.get("brand:wikidata")) and (ja or nm): s = ja or nm; latin = True
        else: return None
    s = re.sub(r"\s*[（(][^（）()]*[）)]\s*$", "", s).strip()           # 後ろの括弧書き（ローマ字・補足）
    if JP.search(s): s = re.sub(r"^[A-Za-z][A-Za-z .'&-]*\s+(?=[^\sA-Za-z])", "", s)   # 前のローマ字「Kairikiya Ramen かいりきや…」
    s = re.sub(r"\s+", " ", s)
    if len(s) > maxlen:
        head = s.split(" ")[0]
        if not latin and 2 <= len(head) <= maxlen and JP.search(head): s = head
        else: return None
    return s or None
