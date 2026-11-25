import os
import glob
import numpy as np
import rasterio

def calculate_indices(red_path, nir_path, swir_path, qa_path, out_dir):
    # Получаем чистое имя сцены (убираем _SR_RED.tif)
    base_name = os.path.basename(red_path).replace('_SR_RED.tif', '').replace('_SR_RED.TIF', '')
    
    print(f"Обработка сцены: {base_name}...")

    with rasterio.open(red_path) as src:
        red = src.read(1).astype(np.float32)
        profile = src.profile.copy()
        
    with rasterio.open(nir_path) as src:
        nir = src.read(1).astype(np.float32)
        
    with rasterio.open(swir_path) as src:
        swir = src.read(1).astype(np.float32)
        
    with rasterio.open(qa_path) as src:
        qa = src.read(1)

    # 1. Масштабирование (Scale и Offset для Level-2)
    SCALE = 0.0000275
    OFFSET = -0.2
    
    # Игнорируем нулевые (пустые) пиксели
    red_m = np.where(red == 0, np.nan, red * SCALE + OFFSET)
    nir_m = np.where(nir == 0, np.nan, nir * SCALE + OFFSET)
    swir_m = np.where(swir == 0, np.nan, swir * SCALE + OFFSET)

    # 2. Маска плохих пикселей (облака, тени и т.д.)
    bad_mask = (
        ((qa >> 1) & 1).astype(bool) | # Dilated cloud
        ((qa >> 3) & 1).astype(bool) | # Cloud
        ((qa >> 4) & 1).astype(bool) | # Cloud shadow
        ((qa >> 5) & 1).astype(bool)   # Snow
    )
    
    # Маска воды (бит 7)
    water_mask = ((qa >> 7) & 1).astype(np.uint8) # 1 = вода, 0 = суша
    
    # Применяем маску плохих пикселей к каналам
    red_m[bad_mask] = np.nan
    nir_m[bad_mask] = np.nan
    swir_m[bad_mask] = np.nan

    # 3. Расчет индексов
    # NDVI
    denom_ndvi = nir_m + red_m
    denom_ndvi[denom_ndvi == 0] = np.nan
    ndvi = (nir_m - red_m) / denom_ndvi
    ndvi = np.clip(ndvi, -1.0, 1.0)
    
    # NDBI
    denom_ndbi = swir_m + nir_m
    denom_ndbi[denom_ndbi == 0] = np.nan
    ndbi = (swir_m - nir_m) / denom_ndbi
    ndbi = np.clip(ndbi, -1.0, 1.0)

    # 4. Сохранение результатов
    out_profile = profile.copy()
    out_profile.update(dtype='float32', nodata=np.nan, count=1, compress='LZW')

    # Сохраняем NDVI
    ndvi_path = os.path.join(out_dir, f"{base_name}_NDVI.tif")
    with rasterio.open(ndvi_path, 'w', **out_profile) as dst:
        dst.write(ndvi, 1)

    # Сохраняем NDBI
    ndbi_path = os.path.join(out_dir, f"{base_name}_NDBI.tif")
    with rasterio.open(ndbi_path, 'w', **out_profile) as dst:
        dst.write(ndbi, 1)

    # Сохраняем водную маску
    out_profile.update(dtype='uint8', nodata=0)
    water_path = os.path.join(out_dir, f"{base_name}_water_mask.tif")
    with rasterio.open(water_path, 'w', **out_profile) as dst:
        dst.write(water_mask, 1)

    print(f"  Сохранено: NDVI, NDBI, Water Mask")

# --- Основной цикл ---
input_dir = "landsat_p148r21"
output_dir = "landsat_p148r21_indices"
os.makedirs(output_dir, exist_ok=True)

# Ищем файлы red (SR_RED) в точности как они сохранены
red_files = glob.glob(os.path.join(input_dir, "*_SR_RED.tif"))

if not red_files:
    print("Файлы red (SR_RED.tif) не найдены.")
else:
    for red_path in red_files:
        # Формируем имена остальных файлов на основе red
        base = red_path.replace('_SR_RED.tif', '')
        
        nir_path = base + '_SR_NIR08.tif'
        swir_path = base + '_SR_SWIR16.tif'
        qa_path = base + '_SR_QA_PIXEL.tif'

        if os.path.exists(nir_path) and os.path.exists(swir_path) and os.path.exists(qa_path):
            try:
                calculate_indices(red_path, nir_path, swir_path, qa_path, output_dir)
            except Exception as e:
                print(f"Ошибка при обработке {os.path.basename(red_path)}: {e}")
        else:
            print(f"Не хватает файлов для {os.path.basename(red_path)}. Пропускаем.")