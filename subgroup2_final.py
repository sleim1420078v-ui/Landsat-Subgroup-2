import os
import csv
import numpy as np
import rasterio
from rasterio.windows import from_bounds

# --- Настройки путей ---
input_dir = "landsat_p148r21"            
qa_dir = "QA_PIXEL"                      
output_dir = "subgroup2_results"         
os.makedirs(output_dir, exist_ok=True)

# --- Читаем список дат ---
scene_ids = []
with open("cloud_free_dates.csv", "r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f, delimiter=";")
    for row in reader:
        scene_ids.append(row["scene_id"])

print(f"Получено сцен от 1-й подгруппы: {len(scene_ids)}")

def process_scene(scene_id):
    print(f"\nОбработка: {scene_id}")

    red_path = os.path.join(input_dir, f"{scene_id}_SR_RED.tif")
    nir_path = os.path.join(input_dir, f"{scene_id}_SR_NIR08.tif")
    swir_path = os.path.join(input_dir, f"{scene_id}_SR_SWIR16.tif")

    if not (os.path.exists(red_path) and os.path.exists(nir_path) and os.path.exists(swir_path)):
        print("  ❌ Не хватает SR файлов, пропускаем.")
        return

    qa_path = os.path.join(qa_dir, f"{scene_id}_QA_PIXEL_tomsk42km.TIF")
    if not os.path.exists(qa_path):
        qa_path = os.path.join(qa_dir, f"{scene_id}_QA_PIXEL.TIF")
    if not os.path.exists(qa_path):
        print("  ❌ Не найден QA_PIXEL от первой подгруппы, пропускаем.")
        return

    # Открываем маску от первой группы, чтобы узнать её координаты
    with rasterio.open(qa_path) as src_qa:
        qa = src_qa.read(1)
        qa_bounds = src_qa.bounds
        qa_profile = src_qa.profile.copy()
        
    # Читаем твои каналы и сразу вырезаем нужный кусок (квадрат 42x42 км)
    with rasterio.open(red_path) as src:
        window = from_bounds(*qa_bounds, transform=src.transform)
        red = src.read(1, window=window).astype(np.float32)
        profile = src.profile.copy()
        profile.update(
            width=qa_profile['width'],
            height=qa_profile['height'],
            transform=src.window_transform(window)
        )

    with rasterio.open(nir_path) as src:
        window = from_bounds(*qa_bounds, transform=src.transform)
        nir = src.read(1, window=window).astype(np.float32)

    with rasterio.open(swir_path) as src:
        window = from_bounds(*qa_bounds, transform=src.transform)
        swir = src.read(1, window=window).astype(np.float32)

    # Масштабирование
    SCALE = 0.0000275
    OFFSET = -0.2
    red_m = np.where(red == 0, np.nan, red * SCALE + OFFSET)
    nir_m = np.where(nir == 0, np.nan, nir * SCALE + OFFSET)
    swir_m = np.where(swir == 0, np.nan, swir * SCALE + OFFSET)

    # Маска облаков
    bad_mask = (
        ((qa >> 1) & 1).astype(bool) |
        ((qa >> 3) & 1).astype(bool) |
        ((qa >> 4) & 1).astype(bool) |
        ((qa >> 5) & 1).astype(bool)
    )
    water_mask = ((qa >> 7) & 1).astype(np.uint8)

    red_m[bad_mask] = np.nan
    nir_m[bad_mask] = np.nan
    swir_m[bad_mask] = np.nan

    # Индексы
    denom_ndvi = nir_m + red_m
    denom_ndvi[denom_ndvi == 0] = np.nan
    ndvi = (nir_m - red_m) / denom_ndvi
    ndvi = np.clip(ndvi, -1.0, 1.0)

    denom_ndbi = swir_m + nir_m
    denom_ndbi[denom_ndbi == 0] = np.nan
    ndbi = (swir_m - nir_m) / denom_ndbi
    ndbi = np.clip(ndbi, -1.0, 1.0)

    # Сохранение
    out_profile = profile.copy()
    out_profile.update(dtype='float32', nodata=np.nan, count=1, compress='LZW')

    with rasterio.open(os.path.join(output_dir, f"{scene_id}_NDVI.tif"), 'w', **out_profile) as dst:
        dst.write(ndvi, 1)

    with rasterio.open(os.path.join(output_dir, f"{scene_id}_NDBI.tif"), 'w', **out_profile) as dst:
        dst.write(ndbi, 1)

    out_profile.update(dtype='uint8', nodata=0)
    with rasterio.open(os.path.join(output_dir, f"{scene_id}_water_mask.tif"), 'w', **out_profile) as dst:
        dst.write(water_mask, 1)

    print("  ✅ Сохранено: NDVI, NDBI, Water Mask")

for scene_id in scene_ids:
    process_scene(scene_id)

print("\n🎉 Готово! Все результаты в папке subgroup2_results")