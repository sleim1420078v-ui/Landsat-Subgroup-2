import os
import requests
from bs4 import BeautifulSoup
from pystac_client import Client

def download_landsat_bands():
    print("=== НАСТРОЙКА ПАРАМЕТРОВ ЗАГРУЗКИ LANDSAT (L2) ===")

    path = int(input("Введите номер Path (например, 180): ").strip())
    row = int(input("Введите номер Row (например, 21): ").strip())
    start_date = input("Введите начальную дату (ГГГГ-ММ-ДД): ").strip()
    end_date = input("Введите конечную дату (ГГГГ-ММ-ДД): ").strip()

    print("\nДоступные каналы Level-2:")
    print("red, nir08, blue, green, swir16, swir22, qa_pixel, lwir11")
    bands_input = input("Введите нужные каналы через запятую (например: red, nir08): ")
    selected_bands = [b.strip().lower() for b in bands_input.split(",")]

    # --- УЧЁТНЫЕ ДАННЫЕ USGS (ERS) ---
    print("\nДля скачивания оригинальных TIFF-файлов требуется вход в систему USGS EROS.")
    usgs_username = "VadimPerminov"
    usgs_password = "1420078vpadim"

    api_url = "https://landsatlook.usgs.gov/stac-server"
    login_url = "https://ers.cr.usgs.gov/login"

    custom_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    # --- АВТОРИЗАЦИЯ ---
    print("\n[0/4] Авторизация на сервере USGS...")
    session = requests.Session()
    session.headers.update(custom_headers)

    try:
        # 1. Получаем страницу логина, чтобы извлечь CSRF-токен
        login_page = session.get(login_url, timeout=30)
        login_page.raise_for_status()

        soup = BeautifulSoup(login_page.content, "html.parser")
        csrf_input = soup.find("input", attrs={"name": "csrf"})
        if not csrf_input or not csrf_input.get("value"):
            print("❌ Не удалось найти CSRF-токен на странице логина. Проверьте доступность сайта.")
            return
        csrf_token = csrf_input["value"]

        # 2. Отправляем логин и пароль
        login_payload = {
            "username": usgs_username,
            "password": usgs_password,
            "csrf": csrf_token,
        }
        login_response = session.post(login_url, data=login_payload, timeout=30)
        login_response.raise_for_status()

        # Простая проверка: после успешного входа в сессии появляются cookies,
        # а редирект обычно уводит с /login. Если остались на /login — вероятно, ошибка.
        if "login" in login_response.url.lower() and "error" in login_response.text.lower():
            print("❌ Не удалось авторизоваться. Проверьте логин и пароль.")
            return

        print("✅ Авторизация прошла успешно. Сессия активна.")

    except Exception as e:
        print(f"❌ Ошибка при авторизации: {e}")
        return

    # --- ПОИСК СЦЕН ---
    print("\n[1/4] Подключение к каталогу STAC...")
    try:
        client = Client.open(api_url, headers=custom_headers)
    except Exception as e:
        print(f"❌ Не удалось подключиться к STAC API: {e}")
        return

    print("[2/4] Поиск подходящих сцен...")
    search_query = client.search(
        collections=["landsat-c2l2-sr"],
        datetime=f"{start_date}/{end_date}",
        query={
            "landsat:wrs_path": {"eq": str(path)},
            "landsat:wrs_row": {"eq": f"{row:03d}"},
        },
    )

    try:
        items = list(search_query.item_collection())
    except Exception as e:
        print(f"❌ Ошибка при чтении результатов поиска: {e}")
        return

    if not items:
        print("❌ Снимков по указанным критериям не найдено.")
        return

    print(f"-> Найдено доступных сцен: {len(items)}")

    output_dir = f"landsat_p{path}r{row}"
    os.makedirs(output_dir, exist_ok=True)

    # --- СКАЧИВАНИЕ (с использованием авторизованной сессии) ---
    print(f"\n[3/4] Начало скачивания каналов в папку '{output_dir}'...")

    for item in items:
        print(item)
        scene_id = item.id
        date_str = item.properties.get("datetime", "")[:10]
        print(f"\nОбработка сцены: {scene_id} (Дата: {date_str})")

        assets = item.assets

        print(assets)

        for band in selected_bands:
            if band not in assets:
                print(f" ⚠️ Канал '{band}' не найден в метаданных этой сцены.")
                continue

            asset = assets[band]
            asset_media_type = (asset.media_type or "").lower()
            asset_href = (asset.href or "").lower()
            href_no_query = asset_href.split("?", 1)[0]

            is_tiff = (
                "tiff" in asset_media_type
                or href_no_query.endswith(".tif")
                or href_no_query.endswith(".tiff")
            )
            if not is_tiff:
                print(f" ⚠️ Ассет '{band}' не является GeoTIFF. Пропускаем.")
                continue

            download_url = asset.href
            filename = os.path.join(output_dir, f"{scene_id}_{band.upper()}.tif")

            if os.path.exists(filename):
                print(f" -> Канал {band} уже скачан, пропускаем.")
                continue

            print(f" -> Скачивание канала {band}...")
            try:
                # ВАЖНО: используем session.get, а не requests.get, чтобы передать cookies авторизации
                response = session.get(
                    download_url,
                    stream=True,
                    timeout=60,
                    allow_redirects=True,
                )
                response.raise_for_status()

                content_type = response.headers.get("Content-Type", "").lower()

                # Если сервер снова вернул HTML — сессия не сработала или ссылка требует иных прав
                if "text/html" in content_type:
                    print(
                        f"    ❌ Сервер вернул HTML вместо TIFF (Content-Type: {content_type}). "
                        "Возможно, сессия истекла или ссылка недоступна для скачивания."
                    )
                    continue

                with open(filename, "wb") as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)

                # Проверка «магических» байтов TIFF
                with open(filename, "rb") as f:
                    magic = f.read(4)

                if magic[:2] not in (b"II", b"MM"):
                    print(f"    ❌ Файл не является TIFF (magic={magic!r}). Удаляем.")
                    os.remove(filename)
                    continue

                size_mb = os.path.getsize(filename) / (1024 * 1024)
                print(f"    ✅ Сохранено: {filename} ({size_mb:.1f} MB)")

            except Exception as e:
                print(f"    ❌ Не удалось скачать {band}: {e}")
                if os.path.exists(filename):
                    try:
                        os.remove(filename)
                    except OSError:
                        pass

    print("\n[4/4] 🎉 Процесс завершен!")

if __name__ == "__main__":
    download_landsat_bands()



