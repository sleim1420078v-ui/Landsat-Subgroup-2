import os
import glob
import numpy as np
import rasterio

def filter_landsat_lwir(lwir_path, qa_path, output_path):
    print(f"Обработка: {os.path.basename(lwir_path)}")
    
    with rasterio.open(lwir_path) as src:
        dn = src.read(1).astype('float32')
        profile = src.profile.copy()
        
    with rasterio.open(qa_path) as src_qa:
        qa_pixel = src_qa.read(1)
        
    # Шаг 1: Маскировка Fill (0)
    fill_mask = (dn == 0)
    dn_masked = np.where(fill_mask, np.nan, dn)
    
    # Шаг 2: Формула пересчёта в C
    lst_celsius = (dn_masked * 0.00341802 + 149.0) - 273.15
    
    # Шаг 3: Маскировка облаков, теней и расширенных облаков (биты 1, 3, 4)
    cloud_shadow_mask = ((qa_pixel >> 1) & 1) | ((qa_pixel >> 3) & 1) | ((qa_pixel >> 4) & 1)
    lst_celsius[cloud_shadow_mask.astype(bool)] = np.nan
    
    # Обновляем профиль для записи (float32, чтобы сохранить NaN)
    profile.update(dtype='float32', nodata=np.nan, count=1)
    
    with rasterio.open(output_path, 'w', **profile) as dst:
        dst.write(lst_celsius, 1)
    print(f"Сохранено: {os.path.basename(output_path)}")

# --- Основной цикл ---
input_dir = "landsat_p148r21"
output_dir = "landsat_p148r21_filtered"
os.makedirs(output_dir, exist_ok=True)

# Ищем все файлы lwir11
lwir_files = glob.glob(os.path.join(input_dir, "*_lwir11.TIF"))
if not lwir_files:
    print("Файлы lwir11 не найдены. Проверьте папку.")
else:
    for lwir_path in lwir_files:
        # Формируем имя файла QA_PIXEL для этой же сцены
        base_name = os.path.basename(lwir_path).replace('_lwir11.TIF', '_qa_pixel.TIF')
        qa_path = os.path.join(input_dir, base_name)
        
        if not os.path.exists(qa_path):
            print(f"Нет QA файла для {base_name}, пропускаем.")
            continue
            
        out_name = os.path.basename(lwir_path).replace('_lwir11.TIF', '_lst_filtered.TIF')
        out_path = os.path.join(output_dir, out_name)
        
        try:
            filter_landsat_lwir(lwir_path, qa_path, out_path)
        except Exception as e:
            print(f"Ошибка при обработке {base_name}: {e}")