import os
import requests
import math
import time

TARGET_URL = os.getenv("TARGET_URL")
TOKEN_GAME = os.getenv("TOKEN_GAME")
DOMAIN = "https://tribalpons.online"


def get_json(url, headers):
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()
    return resp.json()


def post_api(url, headers, payload, label):
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=15)
        ok = r.status_code == 200
        info = ""
        try:
            res = r.json()
            if isinstance(res, dict):
                if res.get("error"):
                    ok = False
                    info = f" - {res['error']}"
                elif "ok" in res:
                    ok = bool(res["ok"])
                elif isinstance(res.get("result"), dict) and "ok" in res["result"]:
                    ok = bool(res["result"]["ok"])
        except ValueError:
            pass
        print(f"  -> {label}: {'BERHASIL' if ok else 'GAGAL'} (Status {r.status_code}){info}")
        return ok
    except Exception as e:
        print(f"  -> Error {label}: {e}")
        return False


def act(url, headers, name, args):
    return post_api(url, headers, {"name": name, "args": args}, f"{name} {args}")


def beli_item(url, headers, inv, gate, item, butuh):
    kurang = max(0, butuh - inv.get(item, 0))
    if kurang <= 0:
        return
    kandidat = [
        g for g in gate
        if g.get("item") == item and g.get("n", 0) > 0 and g.get("id") is not None
    ]
    for g in sorted(kandidat, key=lambda x: x.get("price", float("inf"))):
        if kurang <= 0:
            break
        beli = min(int(g["n"]), kurang)
        if act(url, headers, "gateBuy", [g["id"], beli]):
            kurang -= beli
            inv[item] = inv.get(item, 0) + beli


def ambil_daftar_pasar(domain, headers, item=""):
    urls = [
        f"{domain}/api/market?item={item}" if item else f"{domain}/api/market",
        f"{domain}/api/market",
        f"{domain}/api/market/list",
    ]
    for m_url in urls:
        try:
            resp = requests.get(m_url, headers=headers, timeout=15)
            if resp.status_code == 200:
                r = resp.json()
                if isinstance(r, list):
                    return r
                if isinstance(r, dict):
                    for k in ("list", "lots", "items", "market"):
                        if isinstance(r.get(k), list):
                            return r[k]
        except Exception:
            pass
    return []


def jalankan_siklus():
    if not TARGET_URL or not TOKEN_GAME:
        print("TARGET_URL / TOKEN_GAME kosong!")
        return

    base_url = TARGET_URL.rsplit("/", 1)[0]
    act_url = f"{base_url}/act"
    list_url = f"{DOMAIN}/api/market/list"

    headers = {
        "accept": "*/*",
        "authorization": TOKEN_GAME,
        "content-type": "application/json",
    }

    world_data = get_json(TARGET_URL, headers)
    my_id = world_data.get("id", "")
    s = world_data.get("s", {})
    inv = dict(s.get("inv", {}))
    gate = s.get("gate", [])
    pens = s.get("pens", {})

    # 1. BENGKEL
    rep = [r for r in s.get("repairs", []) if r.get("state") == "waiting"]
    butuh_batu = sum(
        math.ceil(math.ceil((60 - r.get("piece", {}).get("dur", 0)) * 100 / 60) / 10)
        for r in rep
    )
    print(f"Bengkel: butuh {butuh_batu}, stok {inv.get('fix_stone_1', 0)}")
    beli_item(act_url, headers, inv, gate, "fix_stone_1", butuh_batu)

    # 2. AYAM (COOP)
    print("=== AYAM (COOP) ===")
    ayam = list(pens.get("coop", []))
    induk_a = [x for x in ayam if x.get("wasGrown") or x.get("age", 0) >= 2]
    anak_a = [x for x in ayam if not x.get("wasGrown") and x.get("age", 0) < 2]

    if induk_a and not anak_a and all(x.get("litters", 0) >= 3 or x.get("uses", 0) >= 10 for x in induk_a):
        for x in induk_a:
            if act(act_url, headers, "slaughter", ["coop", x["id"]]):
                ayam = [item for item in ayam if item.get("id") != x["id"]]
    elif any(x.get("litters", 0) >= 3 for x in induk_a):
        for x in induk_a:
            if act(act_url, headers, "slaughter", ["coop", x["id"]]):
                ayam = [item for item in ayam if item.get("id") != x["id"]]
        for a in anak_a[2:]:
            if a.get("age", 0) >= 1:
                act(act_url, headers, "youngToLot", ["coop", a["id"]])
    elif len(induk_a) < 2:
        tahan_a = max(0, 2 - len(induk_a))
        for a in anak_a[tahan_a:]:
            if a.get("age", 0) >= 1:
                act(act_url, headers, "youngToLot", ["coop", a["id"]])
    elif any(x.get("litters", 0) in (1, 2) for x in induk_a):
        for a in anak_a:
            if a.get("age", 0) >= 1:
                act(act_url, headers, "youngToLot", ["coop", a["id"]])

    if not ayam:
        beli_item(act_url, headers, inv, gate, "chick", 2)
        for _ in range(min(2, inv.get("chick", 0))):
            if act(act_url, headers, "addAnimal", ["chick"]):
                inv["chick"] = max(0, inv.get("chick", 0) - 1)

    # 3. IKAN, 4. BABI, 5. KAMBING, 6. BEBEK
    aturan = [
        ("pond", 3, 2, 3),
        ("sty", 4, 2, 2),
        ("fold", 3, 2, 2),
        ("duckpond", 2, 1, 3),
        ("meadow", 4, 2, 2),
    ]
    for kandang, usia_dewasa, usia_jual, max_litter in aturan:
        print(f"=== {kandang.upper()} ===")
        lst = list(pens.get(kandang, []))
        induk = [x for x in lst if x.get("wasGrown") or x.get("age", 0) >= usia_dewasa]
        anak = [x for x in lst if not x.get("wasGrown") and x.get("age", 0) < usia_dewasa]
        batas_sembelih_induk = 2 if kandang == "fold" else max_litter

        if induk and not anak and all(x.get("litters", 0) >= max_litter for x in induk):
            urut_tua = sorted(induk, key=lambda x: (x.get("litters", 0), x.get("age", 0)), reverse=True)
            for x in urut_tua[2:]:
                act(act_url, headers, "slaughter", [kandang, x["id"]])
        elif any(x.get("litters", 0) >= batas_sembelih_induk for x in induk):
            for x in induk:
                act(act_url, headers, "slaughter", [kandang, x["id"]])
            if kandang != "duckpond":
                for a in anak[2:]:
                    if a.get("age", 0) >= usia_jual:
                        act(act_url, headers, "youngToLot", [kandang, a["id"]])
        elif len(induk) < 2:
            tahan_anak = max(0, 2 - len(induk))
            for a in anak[tahan_anak:]:
                if a.get("age", 0) >= usia_jual:
                    act(act_url, headers, "youngToLot", [kandang, a["id"]])
        elif any(1 <= x.get("litters", 0) < batas_sembelih_induk for x in induk):
            for a in anak:
                if a.get("age", 0) >= usia_jual:
                    act(act_url, headers, "youngToLot", [kandang, a["id"]])

    # Refresh inventaris terbaru sebelum jual ke pasar
    latest_data = get_json(TARGET_URL, headers)
    inv = latest_data.get("s", {}).get("inv", inv)

    # 7. PAJANG BERULANG KE PASAR
    print("=== JUAL PASAR HARGA TERBAWAH ===")
    target_jual = [
        ("chick", 2, 2, 15),
        ("duckling", 0, 2, 15),
        ("fry_fish", 0, 2, 1),
        ("piglet", 0, 1, 28),
        ("kid_goat", 0, 1, 70),
        ("calf", 0, 2, 100),
    ]

    for item, cadangan, maks_pajang, harga_default in target_jual:
        stok = inv.get(item, 0)
        sisa_boleh_jual = stok - cadangan
        if sisa_boleh_jual > 0:
            daftar_pasar = ambil_daftar_pasar(DOMAIN, headers, item)
            harga_pesaing = [
                x.get("price") for x in daftar_pasar
                if (x.get("item") == item or x.get("goods", {}).get("item") == item)
                and x.get("seller") not in ("You", my_id)
                and isinstance(x.get("price"), (int, float))
                and x.get("price") > 0
            ]
            harga_jual = min(harga_pesaing) if harga_pesaing else harga_default
            print(f"- {item}: stok {stok}, siap jual {sisa_boleh_jual}x @ {harga_jual} SH")

            while sisa_boleh_jual > 0:
                qty_jual = min(maks_pajang, sisa_boleh_jual)
                berhasil = post_api(
                    list_url,
                    headers,
                    {"item": item, "qty": qty_jual, "price": harga_jual},
                    f"Jual {qty_jual}x {item}",
                )
                if not berhasil:
                    break
                sisa_boleh_jual -= qty_jual


def main():
    for putaran in range(1, 6):
        print(f"\n================ PUTARAN {putaran}/5 ================")
        try:
            jalankan_siklus()
        except Exception as e:
            print("Terjadi kesalahan:", e)
        if putaran < 5:
            time.sleep(60)


if __name__ == "__main__":
    main()
