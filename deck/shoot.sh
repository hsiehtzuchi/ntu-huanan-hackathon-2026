#!/bin/bash
# 建置、每頁截圖（全部拍攤開）到 work/deck/、印一頁橫式 PDF 到 deliver/。用法：bash deck/shoot.sh
set -e
cd "$(dirname "$0")"
CH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
# 第 9 頁左圖和一頁 PDF 紅燈卡：長輩模式紅燈原畫面；headless 視窗窄不到 390，和右圖一樣放進 390 寬 iframe 拍
"$CH" --headless=new --hide-scrollbars --allow-file-access-from-files --window-size=390,1400 --virtual-time-budget=3000 \
  --screenshot=assets/e2e_fake_statement_01.png "file://$(python3 -I -c 'import urllib.parse,os;print(urllib.parse.quote(os.path.abspath("edit_shot.html")))')?raw" 2>/dev/null
# 第 9 頁右圖：人審核改價後的畫面，拍完再跑 crop.py 裁副本
"$CH" --headless=new --hide-scrollbars --allow-file-access-from-files --window-size=390,1900 --virtual-time-budget=3000 \
  --screenshot=assets/e2e_fake_statement_01_edit.png "file://$(python3 -I -c 'import urllib.parse,os;print(urllib.parse.quote(os.path.abspath("edit_shot.html")))')" 2>/dev/null
uv run --no-project --with pillow python crop.py
python3 -I build.py
U="file://$(python3 -I -c 'import urllib.parse,os;print(urllib.parse.quote(os.path.abspath("deck.html")))')"
mkdir -p ../work/deck ../deliver
N=$(grep -c '<section class="slide' deck.html)
for i in $(seq 1 $N); do
  "$CH" --headless=new --hide-scrollbars --window-size=1920,1080 --virtual-time-budget=3000 --screenshot="../work/deck/p$i.png" "$U?s=$i&all=1" 2>/dev/null
done
"$CH" --headless=new --hide-scrollbars --window-size=1920,1080 --virtual-time-budget=3000 --screenshot="../work/deck/sheet.png" "$U?print=1" 2>/dev/null
"$CH" --headless=new --no-pdf-header-footer --virtual-time-budget=3000 --print-to-pdf=../deliver/投資話術健檢_一頁.pdf "$U?print=1" 2>/dev/null
ls ../work/deck ../deliver
