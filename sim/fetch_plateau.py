"""PLATEAU 京都市（2025年度）の CityGML zip（約2.7GB）から、必要なメッシュの建物ファイルだけを HTTP の範囲指定で取り出す。
使い方: python sim/fetch_plateau.py list               … zip の中身（bldg）を表示
        python sim/fetch_plateau.py get OUTDIR MESH...  … 指定した3次メッシュの bldg gml を保存
出典：3D都市モデル（Project PLATEAU）京都市（2025年度）（国土交通省）, PDL1.0
"""
import sys, os, io, zipfile, urllib.request

URL = "https://assets.cms.plateau.reearth.io/assets/c8/4c6540-2bcf-4773-b21d-74ad2d9f1ba1/26100_kyoto-shi_city_2025_citygml_1_op.zip"

class HttpFile(io.RawIOBase):
    def __init__(self, url):
        self.url, self.pos = url, 0
        req = urllib.request.Request(url, method="HEAD")
        self.size = int(urllib.request.urlopen(req, timeout=60).headers["Content-Length"])
    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos
    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos
    def readinto(self, b):
        n = min(len(b), self.size - self.pos)
        if n <= 0: return 0
        req = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{self.pos + n - 1}"})
        data = urllib.request.urlopen(req, timeout=300).read()
        b[:len(data)] = data; self.pos += len(data)
        return len(data)

def open_zip():
    return zipfile.ZipFile(io.BufferedReader(HttpFile(URL), buffer_size=1 << 20))

if __name__ == "__main__":
    z = open_zip()
    if sys.argv[1] == "list":
        for i in z.infolist():
            if "/bldg/" in i.filename: print(i.filename, i.file_size, i.compress_size)
    else:
        out, meshes = sys.argv[2], sys.argv[3:]
        os.makedirs(out, exist_ok=True)
        for i in z.infolist():
            fn = os.path.basename(i.filename)
            if "/bldg/" in i.filename and fn.endswith(".gml") and any(fn.startswith(m + "_") for m in meshes):
                print("get", fn, i.file_size, flush=True)
                with z.open(i) as src, open(os.path.join(out, fn), "wb") as dst:
                    while True:
                        c = src.read(1 << 22)
                        if not c: break
                        dst.write(c)
