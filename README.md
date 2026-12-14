# 智選 Gemini 電商 Agent

## 本機
Python 3.12，執行 `python -m venv .venv`，啟用環境後 `pip install -r requirements.txt`。複製 `.env.example` 為 `.env`，從 https://aistudio.google.com/apikey 取得金鑰填入。執行 `python -m uvicorn main:app --reload`，開啟 http://127.0.0.1:8000 。Swagger 位於 /docs。

## Render
將本資料夾內容上傳 GitHub（不含 .env），在 Render 建立 Blueprint 並選擇 repository，填入 GEMINI_API_KEY。也可手動建立 Python Web Service，build/start command 參照 render.yaml。模型可用性依帳號調整。

## 實作與限制
Gemini generateContent API 工具呼叫與結果回傳迴圈。兩個商家使用公開搜尋頁的 JSON-LD Product 資料；動態頁面、缺少 JSON-LD、robots 禁止或 HTTP 錯誤會回報無資料，不繞過限制。品牌官網與政策需提供允許網域的頁面網址；不支援任意品牌關鍵字探索。BRAND_HOSTS 由部署者設定可信官方主機名稱，不可加入不可信網域。價格只接受明確 TWD，庫存依公開結構化欄位。快取為單程序記憶體 15 分鐘，重啟清空。所有商品類型不限分類，但資料覆蓋取決於網站。公開部署前須確認各網站授權與條款；本版無登入，IP 限流為基本防護，建議限制展示對象並設定 API 額度。未使用真實金鑰或外部網站驗證，非正式營運保證。

## 測試
`python -m unittest discover -s tests`。手動測試：預算推薦、商品頁網址、比較兩個網址、政策網址、無效網址、無金鑰、網站拒絕存取。
