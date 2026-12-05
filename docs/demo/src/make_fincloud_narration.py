"""Generate the FinCloud demo narration with Microsoft Edge TTS (zh-TW HsiaoChen).

Run on a computer that can reach the Edge speech service:
    python make_fincloud_narration.py --out fincloud_narration
    python make_fincloud_narration.py --out fincloud_narration_s22 --only S22
    python make_fincloud_narration.py --out fincloud_narration_v4 --only S10 S11 S13 S14 S15 S16 S19 S20
Writes one mp3 per line plus timings.json (word offsets), then zips the folder.
"""
import argparse, asyncio, json, pathlib, shutil

VOICE = "zh-TW-HsiaoChenNeural"
RATE = "+12%"
LINES = [
 ("S01", "第十三組報告：金融業的 MLOps，信用風險模型從開發到雲端部署。"),
 ("S02", "期中之後，我們做了三項修正。"),
 ("S03", "第一，模型不再自動核准，只給建議，由授信人員確認。"),
 ("S04", "第二，每個案件都有自己的解釋因子，不再用全體排名。"),
 ("S05", "第三，漂移偵測率改列為驗證機制，不當作成效。"),
 ("S06", "架構分成兩邊。GitHub 負責程式、自動測試與閘門，部署前要模型負責人核准。"),
 ("S07", "發布工具把模型、程式包與清單存進 S3，再發布新的 Lambda 版本。"),
 ("S08", "放款申請送到 Lambda 評分，結果先寫進 DynamoDB，狀態是待覆核。"),
 ("S09", "最後由授信人員送出決定；資料層的 S3 與 Athena 提供查詢。"),
 ("S10", "模型一更新，開 PR 就自動跑 49 項測試，重新訓練三個模型。"),
 ("S11", "接著檢查漂移與公平性，再通過六道升級閘門。"),
 ("S12", "核准後部署：發布版本、冒煙測試、再移動 live 別名。首次完整部署只花 46 秒。"),
 ("S13", "挑戰者 LightGBM 的 AUC 是 0.7824，冠軍 GBM 是 0.7773，提升達統計顯著。"),
 ("S14", "雲端實測時，live 切到新版本再退回，9 秒內完成。"),
 ("S15", "公平性監控顯示，年齡層的核准建議差距是 9.9 個百分點，仍超過 5 個百分點的門檻。"),
 ("S16", "性別差距是 1.1。這一點我們如實揭露，部署前要由模型負責人核准。"),
 ("S17", "每一次評分都在等人決定。這一筆的違約機率是 0.78，系統附上個案因子。"),
 ("S18", "授信人員決定拒絕；人員、理由與是否推翻建議，只寫入一次。"),
 ("S19", "測試集有 7500 位申請人，違約者有 90.7% 進入人工覆核，六項指標都達標。"),
 ("S20", "每月一百萬次評分加覆核，估計約 19.14 美元；整個專題實際只花了 7.8 美元。"),
 ("S21", "信用風險團隊換上自己的資料與模型，就能沿用同一條流程。謝謝聆聽。"),
 ("S22", "雲端實測都留下證據：Athena 查詢 30000 筆資料，其中違約 6636 筆，每次查詢都有編號。"),
]

async def one(edge_tts, sid, text, out):
    try:
        com = edge_tts.Communicate(text, VOICE, rate=RATE, boundary="WordBoundary")
    except TypeError:  # older edge-tts always emits WordBoundary
        com = edge_tts.Communicate(text, VOICE, rate=RATE)
    words = []
    with open(out / f"{sid}.mp3", "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"text": ch["text"], "start": ch["offset"] / 1e7,
                              "end": (ch["offset"] + ch["duration"]) / 1e7})
    return {"id": sid, "text": text, "words": words}

async def main(out, only=None):
    import edge_tts
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for sid, text in LINES:
        if only and sid not in only:
            continue
        for attempt in range(4):
            try:
                res.append(await one(edge_tts, sid, text, out)); break
            except Exception as e:  # network hiccup: retry
                print(sid, "retry", attempt, e); await asyncio.sleep(2 + attempt * 2)
        else:
            raise SystemExit(f"failed: {sid}")
        print(sid, "ok", len(res[-1]["words"]), "words")
    (out / "timings.json").write_text(json.dumps({"voice": VOICE, "rate": RATE, "lines": res},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.make_archive(str(out), "zip", out)
    print("wrote", str(out) + ".zip")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="fincloud_narration")
    ap.add_argument("--only", nargs="*", help="generate only these line ids, e.g. --only S22")
    a = ap.parse_args()
    asyncio.run(main(pathlib.Path(a.out), set(a.only or [])))
